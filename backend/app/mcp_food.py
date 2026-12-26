"""La comida desde un chat (MCP), fase 1 de `docs/mcp-diseno.md`.

Ninguna regla vive aquí. Leer un día es `get_food_day`, buscar es `search_foods`,
casar un nombre con tus alimentos y decidir cuánto es lo mismo que hace la voz
(`voice.choose_food`, con la marca delante), apuntar es `new_entry` + `add_entries` del diario,
corregir es `correct`, lo mismo que «Corregir» en la app, dar de alta un
alimento es `add_food`, la puerta de `POST /foods`, corregirlo es `fix_food`,
la de `PATCH /foods/{id}`, y deshacer es
`remove_entry`, que también devuelve el plan a como estaba. Lo único
propio del MCP es quién puede escribir, que una llamada repetida no escriba dos
veces y el registro de mejoras.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import asdict, dataclass
from datetime import UTC, date, datetime, time, timedelta
from typing import Literal
from uuid import uuid4

from fastapi import HTTPException
from pydantic import BaseModel, Field, ValidationError, model_validator
from sqlalchemy import delete, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from . import openfoodfacts
from .dish_draft import candidate_foods
from .models import (
    BodyWeight,
    DailyTarget,
    Food,
    LogEntry,
    McpFeedback,
    McpOperation,
    User,
    visible_foods,
)
from .my_measures import (
    keep_estimate,
    measure_label,
    portion_for,
    reset_user_portion,
    set_user_portion,
    standard_measure,
)
from .cooking import (
    FatRefused,
    basis_check,
    basis_hint,
    basis_note,
    check_added_fat,
    density_of,
    fat_in_profile,
    profile_state,
)
from .naming import fold_exercise_name
from . import mcp_dish
from .mcp_dish import DishIn, DishOut, DishUnresolved
from .food_day import read_food_entries
from .nutrition import (
    food_log_date,
    gramos_de_medida,
    gramos_de_volumen,
    gramos_repartidos,
    grams_beyond_100,
    kcal_disagreement,
    restante,
    sumar_nutrientes,
)
from .food_provenance import proposal
from .routers.food_log import (
    add_entries,
    correct,
    habits_for,
    lock_plan_meals,
    new_entry,
    remove_entry,
)
from .energy_balance import EnergyBalance, FoodDay, PreviewKcal, balance_days
from .energy_projection_contract import Projection
from . import food_search
from . import packages as formats
from .product_identity import brand_terms, may_stand_for, requested_state, same_identity
from .routers.foods import (
    BadPackages,
    ImpossibleFigures,
    SameProduct,
    add_food,
    fix_food,
    known_barcode,
)
from .serialization import identity_out, packages_out, provenance_out, to_food_out
from .schemas import (
    MAX_KG,
    MIN_KG,
    FoodIn,
    FoodPatch,
    FoodState,
    MealSlot,
    NutrientBasis,
    NutrientProvenance,
    PackageBasis,
    PackageChange,
    PackageEdit,
    PackageIn,
    PackageOut,
    PortionIn,
    ProductIdentity,
)
from .weight import tendencia
from .ingredient_match import match_ingredient
from .quantity import (
    DECLARED,
    STANDARD,
    Quantity,
    from_portion,
    is_estimated,
    stamp,
)
from .voice import SUPERMERCADO, UNIDAD, Heard, choose_food, line_amount

ToolName = Literal[
    "get_day",
    "get_days",
    "search_foods",
    "find_barcode",
    "preview_food",
    "log_food",
    "edit_entry",
    "undo_entries",
    "create_food",
    "correct_food",
    "log_weight",
    "report_feedback",
    "get_profile",
    "save_notes",
    "preview_plan",
    "save_plan",
    "plan_dish",
    "get_shopping_list",
    "get_activity",
    "log_activity",
    "correct_activity",
    "log_sets",
    "correct_sets",
    "import_recipe",
    "preview_dish",
    "save_dish",
    "get_dish",
    "diagnose_import",
]
SEARCH_RESULTS = 10
# Lo evaluado (rechazado, duplicado, hecho) se borra a los 90 días de cerrarse.
# Lo que nadie ha mirado todavía se queda: no se pierde una queja sin leer.
FEEDBACK_RETENTION = timedelta(days=90)
CLOSED = ("rejected", "duplicate", "done")
OPEN = ("new", "accepted")
# Lo que un chat ya apuntó, en sus manos: se acota para que un fallo de bucle
# no apunte una semana de comidas en una llamada.
MAX_ITEMS = 20
# Lo que vuelve sin apuntar y arregla el chat, no Fitit: no deja señal de mejora.
FOR_THE_CHAT = frozenset({"needs_amount", "basis_mismatch", "fat_in_profile", "fat_target_unresolved"})
# Contar el día a toro pasado es lo normal; una semana atrás basta, y un día
# que no ha llegado no se apunta.
MAX_DAYS_BACK = 7
# Leer varios días de una vez: un mes cabe, y es lo más que se mira de golpe
# («¿cómo voy este mes?»). Más que eso se rechaza entero, no se recorta.
MAX_RANGE_DAYS = 31


class McpRefused(ValueError):
    """Lo que el chat pidió y Fitit no hace. El mensaje es para el modelo."""


# --- Lo que se devuelve ----------------------------------------------------------


class KeptMeasure(BaseModel):
    """Una medida de casa que el chat estimó por primera vez para este alimento y
    que queda como tuya: la próxima «plato» de él pesa lo mismo."""

    label: str
    grams: float


# --- Cocina (#414, `app/cooking.py`) ----------------------------------------------


class VolumeOut(BaseModel):
    """Los mililitros de la línea pasados a gramos con una densidad con fuente."""

    ml: float
    density_g_ml: float
    density_source: str


class SplitOut(BaseModel):
    """La cantidad dada era para `servings` raciones y se comió `eaten`:
    `total_grams` es lo de todas, la línea es tu parte."""

    total_grams: float
    servings: float
    eaten: float


class AddedFatOut(BaseModel):
    """Grasa declarada para otras líneas de la misma llamada (`fat_for`) y su
    alcance: `cooking` (en la sartén: estimación, no se da por absorbida
    entera), `eaten` (entera en el plato) o `extra` (encima de la que ya trae
    un frito). `note` lo dice en claro para contárselo al usuario."""

    scope: str
    for_foods: list[str]
    note: str


class CookingOut(BaseModel):
    """Lo que dice la línea de cocina: cuántos ml eran, cómo se repartió, cómo
    se pesó (`weight_basis`) y si casa con las cifras del alimento
    (`basis_check`: `match`, o `pending` cuando sólo se sabe uno de los dos
    lados; `basis_note` dice qué falta), y la grasa añadida."""

    volume: VolumeOut | None = None
    split: SplitOut | None = None
    weight_basis: Literal["raw", "cooked"] | None = None
    basis_check: Literal["match", "pending"] | None = None
    basis_note: str | None = None
    added_fat: AddedFatOut | None = None


class PackageUse(BaseModel):
    """De qué formato comercial salió la cantidad (#413): cuántos envases
    (`count`, 0.5 es medio), lo que pesa uno entero según la base de las cifras
    (`basis`: 'net' el contenido, 'drained' escurrido) y el formato, con su
    fuente (`format.source`: off, label, brand, supermarket o null) y si se
    confirmó. `by_units`: se contó en unidades del pack («un yogur»)."""

    format: PackageOut
    count: float | None
    grams_per_package: float | None
    basis: Literal["net", "drained"]
    by_units: bool = False
    # Por unidades: lo que pesa una y si lo declara la etiqueta (`true`) o es el
    # medio del envase entre sus unidades (`false`) (#417).
    unit_grams: float | None = None
    unit_grams_declared: bool | None = None


class PackageOption(PackageOut):
    """Un formato entre los que elegir: lo que pesaría un envase entero
    (`grams_per_package`) o, si no se puede decir sin suponer, por qué
    (`reason`)."""

    grams_per_package: float | None = None
    reason: str | None = None


class EntryOut(CookingOut):
    id: int
    # De qué alimento es, para apuntarlo otra vez («lo mismo que ayer»). Nulo si
    # la entrada no tiene alimento detrás.
    food_id: int | None = None
    food: str
    grams: float
    meal: str | None
    kcal: float | None
    protein: float | None
    fat: float | None
    carbs: float | None
    from_chat: bool
    estimated: bool
    # De dónde salió la cantidad y si es una estimación (docs/cantidades.md):
    # `quantity_estimated` null es que no se sabe. `estimated` es lo de
    # siempre y dice lo mismo que `quantity_estimated is true`.
    quantity_source: str | None = None
    quantity_estimated: bool | None = None
    # La medida en que se apuntó («2 cda», «1 plato») y su talla de esa vez
    # ('small' | 'large'; null es la normal). Nulas si se pesó en gramos.
    measure: str | None = None
    measure_count: float | None = None
    measure_size: str | None = None
    kept_measure: KeptMeasure | None = None
    # Sólo al apuntar: el `measure_grams` que mandó el chat y no se usó porque la
    # medida ya era tuya, con lo que hacer si no era un error (2026-12-08).
    ignored_measure_grams: float | None = None
    measure_note: str | None = None
    # Lo que la entrada guarda de su cocina (#414): los ml dichos, si fue un
    # volumen, y cómo se pesó. El resto de `CookingOut`, sólo al apuntarla.
    volume_ml: float | None = None
    # Sólo al apuntar: el formato del que salió (`quantity_source = 'package'`).
    package: PackageUse | None = None


class DayOut(BaseModel):
    """Un día alimentario (corta a las 04:00). Un total `null` es desconocido,
    nunca cero: `unknown` dice cuántas entradas no tienen ese nutriente."""

    date: date
    status: Literal["complete", "empty", "incomplete"]
    entries: list[EntryOut]
    totals: dict[str, float | None]
    unknown: dict[str, int]
    target_kcal: float | None
    remaining_kcal: float | None
    # Actividad, gasto y balance del día (#432). Sólo en get_day/get_days; null
    # donde no se pide (al apuntar).
    energy: EnergyBalance | None = None


class DaysOut(BaseModel):
    """Varios días alimentarios seguidos, el más antiguo primero, cada uno como get_day."""

    days: list[DayOut]


class Portion(BaseModel):
    """Una ración. `estimated`: su peso lo estimó un chat y no lo has confirmado
    (dilo con «≈»); null si nadie apuntó de dónde salió."""

    label: str
    grams: float
    estimated: bool | None = None


class FoundFood(BaseModel):
    """`provisional`: lo dio de alta un chat y el usuario aún no lo ha revisado.
    `identity`: qué producto es (docs/identidad-producto.md). `match`, al buscar:
    'barcode' (es ese producto), 'name' (el nombre entero) o 'partial' (se
    parece): sólo el código identifica. `provenance`: de dónde salen las cifras
    y si alguien las revisó (#412); sólo `official` es una tabla oficial."""

    id: int
    name: str
    brand: str | None
    mine: bool
    provisional: bool
    kcal_100g: float | None
    protein_100g: float | None
    fat_100g: float | None
    carbs_100g: float | None
    portions: list[Portion]
    identity: ProductIdentity | None = None
    match: Literal["barcode", "name", "partial"] | None = None
    # Lo que Fitit sabe de su perfil (#414, `app/cooking.py`): si las cifras son
    # de crudo o de cocinado, si ya traen la grasa de freírlo (`null`: no se
    # sabe, no «sin grasa») y su densidad, si tiene una documentada (aceites).
    profile_state: Literal["raw", "cooked"] | None = None
    fat_in_profile: bool | None = None
    density_g_ml: float | None = None
    provenance: NutrientProvenance | None = None
    # Cómo se vende (#413): los formatos y a qué peso van las cifras por 100 g
    # ('net' o 'drained'; null es que nadie lo ha dicho).
    package_grams: float | None = None
    package_basis: PackageBasis | None = None
    packages: list[PackageOut] = []


class FoodsFound(BaseModel):
    foods: list[FoundFood]


class Candidate(BaseModel):
    """Uno de los alimentos entre los que hay que elegir, con su identidad para
    distinguirlos: marca, súper, variante, estado (fiambre o no) y código."""

    id: int
    name: str
    brand: str | None = None
    identity: ProductIdentity | None = None


class Unresolved(BaseModel):
    """Una línea que no se apuntó. `ambiguous`: elige uno de `candidates` y vuelve
    a llamar con su `food_id`. `missing`: no está entre tus alimentos ni en el
    catálogo: el chat lo busca y lo da de alta con `create_food`. `needs_amount`: di los gramos o
    las piezas (piezas sólo si el alimento tiene peso por pieza). `text` es lo que
    se pidió, o el nombre del alimento si se pidió por `food_id`.
    De cocina (#414): `basis_mismatch`, pesado crudo y las cifras son de
    cocinado o al revés (no se convierte); `fat_in_profile`, grasa para un frito
    que ya la trae; `fat_target_unresolved`, grasa para una línea que no se
    resolvió. `hint` dice qué hacer.
    De envase (#413): `pending_package`, un envase cuyo peso no se puede dar sin
    suponer (`reason`); si hay que elegir formato, vuelve a llamar con su
    `package_id`, y si no, di los gramos."""

    text: str
    status: Literal[
        "ambiguous",
        "missing",
        "needs_amount",
        "basis_mismatch",
        "fat_in_profile",
        "fat_target_unresolved",
        "pending_package",
    ]
    candidates: list[Candidate] = []
    hint: str | None = None
    # Sólo con `pending_package`: por qué y entre qué formatos.
    reason: str | None = None
    packages: list[PackageOption] = []


class DaySoFar(BaseModel):
    """Cómo va el día con lo apuntado (o, en una vista previa, con lo que se
    apuntaría). `null` es desconocido, nunca cero."""

    date: date
    kcal: float | None
    protein: float | None
    target_kcal: float | None
    remaining_kcal: float | None


class LogResult(BaseModel):
    logged: list[EntryOut]
    unresolved: list[Unresolved]
    day: DaySoFar | None = None
    # Con `dish` (#504): el plato apuntado, o por qué su nombre no dice ninguno.
    dish: DishOut | None = None
    dish_unresolved: DishUnresolved | None = None


class PreviewLine(CookingOut):
    """Lo que se apuntaría, con las cifras de Fitit. Para apuntarlo tal cual,
    `log_food` con este `food_id` en vez del nombre y el resto igual.
    `kept_measure`: la medida que al apuntarlo quedaría como tuya."""

    food_id: int
    food: str
    brand: str | None
    grams: float
    meal: str | None
    kcal: float | None
    protein: float | None
    fat: float | None
    carbs: float | None
    estimated: bool
    quantity_source: str | None = None
    quantity_estimated: bool | None = None
    kept_measure: KeptMeasure | None = None
    # El `measure_grams` que no se usaría porque la medida ya es tuya, y por qué.
    ignored_measure_grams: float | None = None
    measure_note: str | None = None
    # De dónde salen las cifras del alimento (#412).
    provenance: NutrientProvenance | None = None
    package: PackageUse | None = None


class PreviewDay(DaySoFar):
    projection: Projection


class Preview(BaseModel):
    lines: list[PreviewLine]
    unresolved: list[Unresolved]
    day: PreviewDay
    # Con `dish` (#504): el plato como una línea con su total y de dónde sale;
    # `lines` son sus ingredientes.
    dish: DishOut | None = None
    dish_unresolved: DishUnresolved | None = None


class EditResult(BaseModel):
    """La entrada como era (`before`) y como queda (`entry`), con cómo va su día.
    Con `before` se corrige de vuelta si la corrección no era la buena."""

    before: EntryOut
    entry: EntryOut
    day: DaySoFar


class CreatedFood(BaseModel):
    """El alimento nuevo: revisado si el usuario lo confirmó en el chat, y si no
    provisional hasta que lo revise en la app. Se apunta ya con `log_food` y
    este `id`."""

    id: int
    name: str
    brand: str | None
    provisional: bool
    kcal_100g: float | None
    protein_100g: float | None
    fat_100g: float | None
    carbs_100g: float | None
    fiber_100g: float | None
    portions: list[Portion]
    source: str
    # El envase que se guardó: el de Open Food Facts si lo daba en gramos, si
    # no el que mandó el chat. Así el chat ve cuál quedó.
    package_grams: float | None = None
    provenance: NutrientProvenance | None = None
    packages: list[PackageOut] = []
    package_basis: PackageBasis | None = None


class BarcodeFound(BaseModel):
    """Lo que hay detrás de un código: un alimento que ya se puede apuntar
    (`food`), las cifras de Open Food Facts para darlo de alta con
    `create_food(barcode=...)`, o por qué no hay ninguna de las dos."""

    barcode: str
    food: FoundFood | None = None
    name: str | None = None
    brand: str | None = None
    # '100g' o '100ml': en una bebida las cifras de OFF son por 100 ml.
    per: str | None = None
    kcal_100g: float | None = None
    protein_100g: float | None = None
    fat_100g: float | None = None
    carbs_100g: float | None = None
    fiber_100g: float | None = None
    # 'unknown': OFF no lo tiene. 'unusable': lo tiene a medias (`reason`).
    # 'offline': no se le pudo preguntar. En los tres, la etiqueta.
    refusal: Literal["unknown", "unusable", "offline"] | None = None
    # De dónde salen las cifras de la propuesta: Open Food Facts por ese código,
    # nunca oficial (#412). Con `food`, va dentro del alimento.
    provenance: NutrientProvenance | None = None
    reason: str | None = None
    # De dónde salió: 'mine', 'catalogue', 'open_food_facts' (cifras para
    # darlo de alta, nada escrito) o por qué no: 'unknown', 'unusable', 'offline'.
    resolution: (
        Literal["mine", "catalogue", "open_food_facts", "unknown", "unusable", "offline"] | None
    ) = None


class UndoResult(BaseModel):
    undone: list[int]


class FeedbackOut(BaseModel):
    id: int
    status: str
    occurrences: int


# --- Lo que entra ---------------------------------------------------------------


class ItemIn(BaseModel):
    """Una cosa comida: por nombre (`name`) o por id (`food_id`), con `grams`,
    `pieces` (unidades: «2 huevos») o una medida de casa (`measure` y `count`:
    «medio plato»). Sin cantidad, Fitit usa la tuya de siempre si la hay."""

    name: str | None = Field(default=None, min_length=1, max_length=80)
    food_id: int | None = None
    brand: str | None = Field(
        default=None,
        min_length=1,
        max_length=60,
        description="The brand or supermarket as the user said it (Hacendado, Mercadona, "
        "Danone), kept out of `name`. Omit it if the user did not say one.",
    )
    grams: float | None = Field(default=None, gt=0, le=5000)
    pieces: float | None = Field(default=None, gt=0, le=50)
    measure: str | None = Field(
        default=None,
        min_length=1,
        max_length=40,
        description='A house measure as the user said it, in Spanish: "cucharada", '
        '"cucharadita", "vaso", "taza" (standard sizes) or "plato", "cuenco", "cucharón", '
        '"ración"... With `count`, instead of grams or pieces.',
    )
    count: float | None = Field(
        default=None, gt=0, le=50, description="How many of `measure` (0.5 for half). Default 1."
    )
    measure_grams: float | None = Field(
        default=None,
        gt=0,
        le=2000,
        description="Your estimate of the grams of ONE `measure` of this food. Fitit uses it "
        "only the first time and keeps it as the user's measure for this food; once kept, "
        "the kept weight wins. Entries logged with it stay marked as estimates until the "
        "user confirms the measure.",
    )
    estimated: bool = Field(
        default=False,
        description="True when you estimated the grams or pieces because the user did not "
        "say how much. Fitit logs it marked as an estimate.",
    )
    ml: float | None = Field(
        default=None,
        gt=0,
        le=2000,
        description="Millilitres, instead of grams, pieces or a measure (\"10 ml de aceite\"). "
        "Fitit turns them into grams only with a documented density (cooking oils); for "
        "anything else the line comes back asking for grams.",
    )
    weighed: Literal["raw", "cooked"] | None = Field(
        default=None,
        description="How the amount was weighed, raw or cooked, when the user said it or "
        "it is plain from what they cooked. Fitit never converts between the two: if the "
        "food's figures are the other one, the line comes back to fix.",
    )
    split_servings: float | None = Field(
        default=None,
        gt=0,
        le=50,
        description="The amount given was for this many servings (the oil of a dish for "
        "two): Fitit logs the user's share, split evenly.",
    )
    eaten_servings: float | None = Field(
        default=None,
        gt=0,
        le=50,
        description="How many of `split_servings` the user ate. Default 1.",
    )
    fat_for: list[int] | None = Field(
        default=None,
        min_length=1,
        max_length=MAX_ITEMS,
        description="This item is fat (oil, butter) used to cook or dress other items of "
        "this same call: their positions in `items`, from 0. Give `fat_scope` too.",
    )
    fat_scope: Literal["cooking", "eaten", "extra"] | None = Field(
        default=None,
        description='With fat_for. "cooking": put in the pan or tray; how much was '
        'absorbed is unknown, so it is logged as an estimate. "eaten": all of it ended on '
        'the plate (dressing, spray on the food). "extra": on top of the frying fat a fried '
        "food's figures already include (fat_in_profile: true); the only way to add fat to "
        "such a food.",
    )
    package_id: int | None = Field(
        default=None,
        description='With a package `measure` ("medio bote", "una lata"): the id of the '
        "package format to use, from a `pending_package` line's `packages`.",
    )

    @model_validator(mode="after")
    def _one_food_one_amount(self) -> ItemIn:
        if (self.name is None) == (self.food_id is None):
            raise ValueError("give either name or food_id")
        if self.grams is not None and self.pieces is not None:
            raise ValueError("give grams or pieces, not both")
        if self.ml is not None and (
            self.grams is not None or self.pieces is not None or self.measure is not None
        ):
            raise ValueError("give ml alone, not with grams, pieces or a measure")
        if self.eaten_servings is not None and self.split_servings is None:
            raise ValueError("eaten_servings goes with split_servings")
        if (self.eaten_servings or 1) > (self.split_servings or 1) and self.split_servings:
            raise ValueError("eaten_servings cannot be more than split_servings")
        if (self.fat_for is None) != (self.fat_scope is None):
            raise ValueError("fat_for and fat_scope go together: what the fat was for, and its scope")
        if self.measure is not None and (self.grams is not None or self.pieces is not None):
            raise ValueError("with a measure, give count (and measure_grams), not grams or pieces")
        if self.measure is None and (
            self.count is not None or self.measure_grams is not None or self.package_id is not None
        ):
            raise ValueError("count, measure_grams and package_id go with a measure")
        if (
            self.estimated
            and self.grams is None
            and self.pieces is None
            and self.measure is None
            and self.ml is None
        ):
            raise ValueError("estimated needs grams or pieces: the amount you estimated")
        return self


# --- Leer -----------------------------------------------------------------------


def _entry_from_row(entry: LogEntry) -> EntryOut:
    return EntryOut(
        id=entry.id,
        food_id=entry.food_id,
        food=entry.food_name_snapshot,
        grams=entry.grams,
        meal=entry.meal_slot,
        kcal=entry.kcal,
        protein=entry.protein,
        fat=entry.fat,
        carbs=entry.carbs,
        # De un chat es lo que apuntó una llamada MCP, estimado o no: el origen
        # ya no basta, porque lo estimado va como `estimated`, igual que en la app.
        from_chat=entry.mcp_operation_id is not None,
        estimated=is_estimated(entry),
        quantity_source=entry.quantity_source,
        quantity_estimated=entry.quantity_estimated,
        measure=entry.measure,
        measure_count=entry.measure_count,
        measure_size=entry.measure_size,
        weight_basis=entry.weight_basis,
        volume_ml=entry.volume_ml,
    )


MAIN_NUTRIENTS =("kcal", "protein", "fat", "carbs", "fiber")


def _day_out(day: date, entries: list[LogEntry], target: float | None) -> DayOut:
    totals, unknown = sumar_nutrientes(entries)
    status = "empty" if not entries else "incomplete" if unknown.get("kcal") else "complete"
    return DayOut(
        date=day,
        status=status,
        entries=[_entry_from_row(e) for e in entries],
        totals={n: totals.get(n) for n in MAIN_NUTRIENTS},
        unknown={n: unknown.get(n, 0) for n in MAIN_NUTRIENTS},
        target_kcal=target,
        remaining_kcal=restante(target, totals.get("kcal")),
    )


async def _day_range(session: AsyncSession, user_id: int, first: date, last: date) -> list[DayOut]:
    entries = await read_food_entries(session, user_id, first, last)
    user = await session.get(User, user_id)
    # Como read_target: el congelado si existe, el del perfil en otro caso.
    # La consulta por rango conserva los dos caminos de solo lectura.
    rows = await session.execute(
        select(DailyTarget.log_date, DailyTarget.kcal).where(
            DailyTarget.user_id == user_id, DailyTarget.log_date.between(first, last)
        )
    )
    targets = {day: kcal for day, kcal in rows}
    dates = (first + timedelta(days=i) for i in range((last - first).days + 1))
    return [
        _day_out(day, entries.get(day, []), targets.get(day, user.objetivo_kcal)) for day in dates
    ]


async def read_day(session: AsyncSession, user_id: int, day: date) -> DayOut:
    (read,) = await _day_range(session, user_id, day, day)
    return read


async def read_days(
    session: AsyncSession, user_id: int, first: date, last: date, today: date
) -> DaysOut:
    """Cada día como `read_day`: un total desconocido sigue siendo
    `null`, nunca cero, y no se suma nada entre días. Un rango que no se puede
    leer entero se rechaza: recortarlo daría por leído lo que no se leyó."""
    if last > today:
        raise McpRefused(
            f"{last.isoformat()} has not come yet: to_day goes up to today ({today.isoformat()})."
        )
    if first > last:
        raise McpRefused("from_day must not be after to_day.")
    span = (last - first).days + 1
    if span > MAX_RANGE_DAYS:
        raise McpRefused(
            f"get_days reads at most {MAX_RANGE_DAYS} days at once ({span} asked). "
            "Ask for a shorter range, or several."
        )
    return DaysOut(days=await _day_range(session, user_id, first, last))


async def with_energy(
    session: AsyncSession,
    user_id: int,
    days: list[DayOut],
    *,
    as_of: datetime,
    preview: PreviewKcal | None = None,
) -> list[DayOut]:
    """Los días con su balance (`energy_balance`), una lectura para todos."""
    food_today = food_log_date(as_of)
    foods = [
        FoodDay(
            date=d.date,
            intake_kcal=d.totals.get("kcal"),
            unknown_kcal=d.unknown.get("kcal", 0),
            meals=len({e.meal for e in d.entries if e.meal}),
            target_kcal=d.target_kcal,
            finished=d.date < food_today,
            has_entries=bool(d.entries),
        )
        for d in days
    ]
    balances = await balance_days(session, user_id, foods, as_of=as_of, preview=preview)
    return [d.model_copy(update={"energy": balances[d.date]}) for d in days]


async def find_foods(
    session: AsyncSession, user_id: int, text: str | None, brand: str | None = None
) -> FoodsFound:
    """La búsqueda de la app (`app/food_search.py`); con marca, sólo esa marca
    (decidido el 2026-12-06).

    La marca se entiende como al apuntar (`brand_terms`: «Mercadona» es
    Hacendado) y filtra: si no hay nada de esa marca no sale otra. Con sólo la
    marca lista lo de esa marca, lo tuyo primero. Sin texto ni marca no hay nada
    que buscar: la caja vacía de la app enseña tu estantería, pero al chat eso
    no le contesta ninguna pregunta.
    """
    text = (text or "").strip()
    brand = brand.strip() if brand and brand.strip() else None
    if not text and not brand:
        raise McpRefused("Give a text to search for, a brand, or both.")
    found = await food_search.search(session, user_id, text, brand=brand)
    return FoodsFound(
        foods=[_found(to_food_out(f, user_id), match) for f, match in found[:SEARCH_RESULTS]]
    )


def _found(f, match: str | None = None) -> FoundFood:
    """Un `FoodOut` de la app, como lo ve el chat."""
    return FoundFood(
        id=f.id,
        name=f.name,
        brand=f.brand,
        mine=f.is_mine,
        provisional=f.needs_review,
        kcal_100g=f.kcal_100g,
        protein_100g=f.protein_100g,
        fat_100g=f.fat_100g,
        carbs_100g=f.carbs_100g,
        portions=[Portion(label=p.label, grams=p.grams, estimated=p.estimated) for p in f.portions],
        identity=f.identity,
        match=match,
        profile_state=profile_state(f),
        fat_in_profile=fat_in_profile(f),
        density_g_ml=density.g_ml if (density := density_of(f)) else None,
        provenance=f.provenance,
        package_grams=f.package_grams,
        package_basis=f.package_basis,
        packages=f.packages,
    )


# --- El código de barras ----------------------------------------------------------
# Las cifras del producto, no las que el chat encuentre por la web (decidido el
# 2026-12-06). Mismo camino que el escáner de la app: lo tuyo, el catálogo y,
# si no, Open Food Facts. Leer no escribe nada.


def _barcode(value: str) -> str:
    code = value.strip()
    if not openfoodfacts.looks_like_a_barcode(code):
        raise McpRefused(f'"{value}" is not a barcode: give the 8 or 13 digits under the bars')
    return code


async def _ask_off(code: str) -> openfoodfacts.Scanned | BarcodeFound:
    """La ficha de OFF, o por qué no la hay. `openfoodfacts.fetch` se lee en cada
    llamada, no al importar, para que la suite la sustituya sin red."""
    try:
        return openfoodfacts.read_product(code, await openfoodfacts.fetch(code))
    except openfoodfacts.NotFound:
        return BarcodeFound(barcode=code, refusal="unknown", resolution="unknown")
    except openfoodfacts.Unusable as refused:
        return BarcodeFound(
            barcode=code, refusal="unusable", reason=refused.reason, resolution="unusable"
        )
    except openfoodfacts.Unreachable:
        return BarcodeFound(barcode=code, refusal="offline", resolution="offline")


async def find_barcode(session: AsyncSession, user_id: int, value: str) -> BarcodeFound:
    code = _barcode(value)
    known = await known_barcode(session, user_id, code)
    if known is not None:
        return BarcodeFound(
            barcode=code,
            food=_found(to_food_out(known, user_id), "barcode"),
            resolution="mine" if known.user_id == user_id else "catalogue",
        )
    read = await _ask_off(code)
    if isinstance(read, BarcodeFound):
        return read
    n = read.nutrients
    return BarcodeFound(
        barcode=code,
        name=read.name,
        brand=read.brand,
        per=read.per,
        kcal_100g=n["kcal"],
        protein_100g=n["protein"],
        fat_100g=n["fat"],
        carbs_100g=n["carbs"],
        fiber_100g=n["fiber"],
        resolution="open_food_facts",
        provenance=provenance_out(proposal(code, read.per)),
    )


def moment_for(day: date | None, now: datetime) -> datetime:
    """El instante con el que se apunta: ahora para hoy, el mediodía de otro día.

    Sólo de `MAX_DAYS_BACK` días atrás a hoy: lo que se cuenta tarde entra en su
    día, y un día que no ha llegado no se apunta."""
    today = food_log_date(now)
    if day is None or day == today:
        return now
    if not today - timedelta(days=MAX_DAYS_BACK) <= day < today:
        raise McpRefused(
            f"can only log from {MAX_DAYS_BACK} days ago to today ({today.isoformat()})"
        )
    return datetime.combine(day, time(12), tzinfo=now.tzinfo)


def _plus(total: float | None, values) -> float | None:
    """Suma que no convierte lo desconocido en cero (`NULL` no es `0`)."""
    for value in values:
        if total is None or value is None:
            return None
        total += value
    return total


def _day_so_far(read: DayOut, extra=()) -> DaySoFar:
    def base(nutrient):
        total = read.totals.get(nutrient)
        return 0.0 if total is None and read.status == "empty" else total

    kcal = _plus(base("kcal"), [line.kcal for line in extra])
    protein = _plus(base("protein"), [line.protein for line in extra])
    return DaySoFar(
        date=read.date,
        kcal=kcal,
        protein=protein,
        target_kcal=read.target_kcal,
        remaining_kcal=restante(read.target_kcal, kcal),
    )


async def day_so_far(session: AsyncSession, user_id: int, day: date) -> DaySoFar:
    return _day_so_far(await read_day(session, user_id, day))


async def preview_items(
    session: AsyncSession,
    user_id: int,
    items: list[ItemIn],
    meal_slot: MealSlot | None,
    moment: datetime,
    *,
    as_of: datetime,
    dish: DishIn | None = None,
) -> Preview:
    """Lo que `log_food` apuntaría con estos mismos datos, sin escribir nada.

    Es el mismo `_resolve` y el mismo pesado (`new_entry`, sin añadirla a la
    sesión): lo que el chat anuncia es lo que luego entra en el diario."""
    items, plan, dish_unresolved = await _with_dish(session, user_id, items, dish)
    # Leer no escribe: las señales de lo que no se resolvió las deja `log_food`.
    resolved, unresolved, _ = await _resolve(session, user_id, items)
    lines = []
    for line in resolved:
        entry = line.entry(user_id=user_id, moment=moment, meal_slot=meal_slot)
        lines.append(
            PreviewLine(
                food_id=line.food.id,
                food=line.food.name,
                brand=line.food.brand,
                grams=line.grams,
                meal=meal_slot,
                kcal=entry.kcal,
                protein=entry.protein,
                fat=entry.fat,
                carbs=entry.carbs,
                estimated=is_estimated(entry),
                quantity_source=entry.quantity_source,
                quantity_estimated=entry.quantity_estimated,
                kept_measure=line.kept,
                ignored_measure_grams=line.ignored_measure_grams,
                measure_note=line.measure_note,
                provenance=provenance_out(line.food),
                **line.cooking.model_dump(),
                package=line.package,
            )
        )
    read = await read_day(session, user_id, food_log_date(moment))
    extra_kcal = None if unresolved else _plus(0.0, (line.kcal for line in lines))
    (with_projection,) = await with_energy(
        session, user_id, [read], as_of=as_of, preview=PreviewKcal(extra_kcal)
    )
    day = PreviewDay(
        **_day_so_far(read, lines).model_dump(), projection=with_projection.energy.projection
    )
    return Preview(
        lines=lines,
        unresolved=unresolved,
        day=day,
        dish=_dish_total(plan, lines, unresolved),
        dish_unresolved=dish_unresolved,
    )


async def _with_dish(session: AsyncSession, user_id: int, items: list[ItemIn], dish: DishIn | None):
    """Los items que se apuntan, el plato al que pertenecen y, si su nombre no
    dice ningún plato tuyo, por qué. Sin `dish`, los items tal cual (#504)."""
    if dish is None:
        if not items:
            raise McpRefused("give the items eaten, or a dish")
        return items, None, None
    try:
        plan = await mcp_dish.plan_dish(session, user_id, dish, bool(items))
    except ValueError as refused:
        raise McpRefused(str(refused)) from refused
    if isinstance(plan, DishUnresolved):
        return [], None, plan
    if plan.ingredients is not None:
        items = [
            ItemIn(food_id=i.food_id, grams=i.grams, estimated=i.estimated)
            for i in plan.ingredients
        ]
    return items, plan, None


async def _to_log(session: AsyncSession, user_id: int, items: list[ItemIn], dish: DishIn | None):
    """Lo que `log_food` apunta: el plato, si lo hay, y las líneas resueltas."""
    items, plan, dish_unresolved = await _with_dish(session, user_id, items, dish)
    resolved, unresolved, no_portion = await _resolve(session, user_id, items)
    if plan is not None and unresolved:
        # Un plato se apunta entero o no se apunta: lo que falte, otra llamada
        # lo haría un segundo plato.
        resolved = []
    return plan, dish_unresolved, resolved, unresolved, no_portion


def _dish_total(plan, lines, unresolved) -> DishOut | None:
    """El plato con su total. Con algo sin resolver el total no se sabe."""
    if plan is None:
        return None
    out = plan.out.model_copy()
    if not unresolved:
        out.kcal = _round_total(_plus(0.0, (line.kcal for line in lines)))
        out.protein = _round_total(_plus(0.0, (line.protein for line in lines)))
    return out


def _group(plan, entries: list[LogEntry], unresolved) -> DishOut | None:
    """Junta las tomas en un plato del diario (#503): mismo `group_id`, y el
    nombre y las raciones congelados en cada una."""
    if plan is None or not entries:
        return None
    out = _dish_total(plan, entries, unresolved)
    out.group_id = uuid4().hex
    for entry in entries:
        entry.group_id = out.group_id
        entry.group_name = out.name
        entry.group_servings = out.servings
        entry.dish_id = out.dish_id
    return out


def _round_total(value: float | None) -> float | None:
    return None if value is None else round(value, 2)


def _source(quantity: Quantity) -> str:
    """Unos gramos que puso el chat sin que los dijeras van como `estimated`, la
    misma marca que lo comido fuera: la app los enseña «~300 g · estimado».
    También los de una medida tuya que el chat estimó y no has confirmado."""
    return "estimated" if quantity.estimated else "mcp"


# --- Escribir una vez -----------------------------------------------------------


def _request_hash(payload: dict) -> str:
    return hashlib.sha256(json.dumps(payload, sort_keys=True, default=str).encode()).hexdigest()


async def _replay(session, user_id, client_id, tool, request_id, request_hash) -> str | None:
    """Lo que ya se contestó a esta misma petición, o `None` si es nueva."""
    done = await session.scalar(
        select(McpOperation).where(
            McpOperation.user_id == user_id,
            McpOperation.client_id == client_id,
            McpOperation.tool == tool,
            McpOperation.request_id == request_id,
        )
    )
    if done is None:
        return None
    if done.request_hash != request_hash:
        raise McpRefused(
            f"request id {request_id!r} was already used for another request; "
            "use a new request id for a new request"
        )
    return done.result_json


async def _once(session, user_id, client_id, tool, request_id, payload, work, result_type):
    """Hace `work` una sola vez por `request_id`: repetirla devuelve lo mismo."""
    request_hash = _request_hash(payload)
    stored = await _replay(session, user_id, client_id, tool, request_id, request_hash)
    if stored is not None:
        return result_type.model_validate_json(stored)
    operation = McpOperation(
        user_id=user_id,
        client_id=client_id,
        tool=tool,
        request_id=request_id,
        request_hash=request_hash,
        result_json="{}",
    )
    try:
        # La operación va primero: con dos llamadas iguales a la vez, la segunda
        # choca aquí con la clave única (Postgres la hace esperar a que la
        # primera confirme) antes de escribir nada.
        session.add(operation)
        await session.flush()
        result = await work(operation)
        operation.result_json = result.model_dump_json()
        await session.commit()
    except IntegrityError:
        # Gana la primera, y esta contesta lo mismo que ella.
        await session.rollback()
        stored = await _replay(session, user_id, client_id, tool, request_id, request_hash)
        if stored is None:  # pragma: no cover - otro choque, no el de la clave: que suba
            raise
        return result_type.model_validate_json(stored)
    return result


# --- Apuntar --------------------------------------------------------------------


async def log_items(
    session: AsyncSession,
    user_id: int,
    client_id: str,
    request_id: str,
    items: list[ItemIn],
    meal_slot: MealSlot | None,
    moment: datetime,
    day: date | None = None,
    dish: DishIn | None = None,
) -> LogResult:
    payload = {"items": [i.model_dump() for i in items], "meal_slot": meal_slot, "day": day}
    if dish is not None:
        # Sólo con plato: sin él, la huella de una petición es la de siempre.
        payload["dish"] = dish.model_dump()

    async def work(operation: McpOperation) -> LogResult:
        plan, dish_unresolved, resolved, unresolved, no_portion = await _to_log(
            session, user_id, items, dish
        )
        entries = [
            line.entry(user_id=user_id, moment=moment, meal_slot=meal_slot) for line in resolved
        ]
        for entry in entries:
            entry.mcp_operation_id = operation.id
        dish_out = _group(plan, entries, unresolved)
        for line in resolved:
            if line.kept is not None:
                keep_estimate(session, line.food, user_id, line.kept.label, line.kept.grams)
        await add_entries(session, user_id, entries)
        # Sólo el nombre: ni la cantidad ni el resto de la comida. En orden de
        # huella y sin repetir, para que dos llamadas que tocan los mismos
        # incidentes los bloqueen en el mismo orden y no se interbloqueen.
        # Sin cantidad no es un hueco de Fitit (el chat tiene que preguntarla);
        # piezas de un alimento sin peso por pieza, sí.
        # Lo de cocina (`basis_mismatch`, `fat_*`) lo arregla el chat, tampoco.
        details = {f'{u.status}: "{u.text}"' for u in unresolved if u.status not in FOR_THE_CHAT}
        details |= {f'no weight per piece: "{name}"' for name in no_portion}
        if details:
            await purge_feedback(session, user_id)
        for detail in sorted(details, key=lambda d: _fingerprint("signal", "log_food", d)):
            await record_feedback(
                session,
                user_id,
                client_id,
                kind="signal",
                tool="log_food",
                intent="log a food by name",
                detail=detail,
            )
        logged = []
        for entry, line in zip(entries, resolved, strict=True):
            out = _entry_from_row(entry)
            out.kept_measure = line.kept
            out.ignored_measure_grams = line.ignored_measure_grams
            out.measure_note = line.measure_note
            for name, value in line.cooking:
                setattr(out, name, value)
            out.package = line.package
            logged.append(out)
        return LogResult(
            logged=logged,
            unresolved=unresolved,
            day=await day_so_far(session, user_id, food_log_date(moment)),
            dish=dish_out,
            dish_unresolved=dish_unresolved,
        )

    return await _once(
        session, user_id, client_id, "log_food", request_id, payload, work, LogResult
    )


async def _resolve(session: AsyncSession, user_id: int, items: list[ItemIn]):
    names = [i.name for i in items if i.name]
    by_name = await candidate_foods(session, user_id, names) if names else []
    ids = [i.food_id for i in items if i.food_id is not None]
    by_id = (
        {
            f.id: f
            for f in (
                await session.execute(
                    select(Food)
                    .options(selectinload(Food.aliases), selectinload(Food.portions))
                    .where(Food.id.in_(ids), visible_foods(user_id))
                )
            ).scalars()
        }
        if ids
        else {}
    )
    habits = await habits_for(session, user_id, [f.id for f in by_name] + list(by_id))

    # Por posición: la grasa de una línea se refiere a otras por su sitio en
    # `items` (`fat_for`), así que primero se resuelve cada una y luego la grasa.
    slots: list[_Line | Unresolved] = []
    no_portion = set()
    for item in items:
        text = item.name or str(item.food_id)
        heard = Heard(
            text=text,
            name=item.name or "",
            quantity=item.grams if item.grams is not None else item.pieces,
            unit="g" if item.grams is not None else None,
        )
        if item.food_id is not None:
            food = by_id.get(item.food_id)
            if food is None:
                slots.append(Unresolved(text=text, status="missing"))
                continue
            # Por id, el chat lo reconoce por su nombre, no por el número.
            text = food.name
            heard = Heard(text=text, name=food.name, quantity=heard.quantity, unit=heard.unit)
            amount = _amount(item, heard, food, user_id, habits)
        else:
            status, food, candidates = _pick(item, by_name, user_id, habits)
            if food is None:
                slots.append(
                    Unresolved(
                        text=text,
                        status=status,
                        candidates=[
                            Candidate(
                                id=f.id, name=f.name, brand=f.brand, identity=identity_out(f)
                            )
                            for f in candidates
                        ],
                    )
                )
                continue
            amount = _amount(item, heard, food, user_id, habits)
        pending = amount.get("pending")
        if pending is not None:
            slots.append(
                Unresolved(
                    text=text,
                    status="pending_package",
                    hint=_PENDING_HINTS[pending.reason].format(food=food.name),
                    reason=pending.reason,
                    packages=[_option_out(o) for o in pending.options],
                )
            )
            continue
        if amount.get("grams") is None:
            slots.append(Unresolved(text=text, status="needs_amount", hint=amount.get("hint")))
            if item.pieces is not None:
                no_portion.add(food.name)
            continue
        slots.append(_cook(item, text, food, amount))
    for index, item in enumerate(items):
        if item.fat_for is not None and isinstance(slots[index], _Line):
            slots[index] = _added_fat(index, item, slots)
    resolved = [s for s in slots if isinstance(s, _Line)]
    unresolved = [s for s in slots if isinstance(s, Unresolved)]
    return resolved, unresolved, no_portion


@dataclass
class _Line:
    """Una línea resuelta: el alimento, sus gramos (tu parte, si se repartió) y
    de dónde salen, y lo que dice de su cocina (#414)."""

    food: Food
    grams: float
    measure: str | None
    count: float | None
    quantity: Quantity
    kept: KeptMeasure | None
    cooking: CookingOut
    # De qué formato comercial salió la cantidad (#413), si salió de uno.
    package: "PackageUse | None" = None
    # El `measure_grams` que la medida tuya dejó sin usar, y qué decirle al chat.
    ignored_measure_grams: float | None = None
    measure_note: str | None = None

    def entry(self, *, user_id: int, moment: datetime, meal_slot) -> LogEntry:
        """La entrada que apuntaría, sin añadirla a la sesión (preview y log igual)."""
        entry = new_entry(
            self.food,
            self.grams,
            user_id=user_id,
            moment=moment,
            meal_slot=meal_slot,
            entry_source=_source(self.quantity),
            measure=self.measure,
            measure_count=self.count,
            quantity=self.quantity,
        )
        entry.weight_basis = self.cooking.weight_basis
        entry.volume_ml = self.cooking.volume.ml if self.cooking.volume else None
        return entry


def _cook(item: ItemIn, text: str, food: Food, amount: dict) -> _Line | Unresolved:
    """Reparto entre raciones y crudo/cocinado de una línea con gramos. Ni
    factores de cocción ni de merma: lo que no casa vuelve al chat."""
    check = basis_check(item.weighed, food)
    if check == "mismatch":
        return Unresolved(text=text, status="basis_mismatch", hint=basis_hint(item.weighed, food))
    grams = amount["grams"]
    count = amount.get("measure_count")
    volume = amount.get("volume")
    split = None
    if item.split_servings is not None:
        eaten = item.eaten_servings or 1
        split = SplitOut(total_grams=grams, servings=item.split_servings, eaten=eaten)
        grams = gramos_repartidos(grams, item.split_servings, eaten)
        if count is not None:
            count = gramos_repartidos(count, item.split_servings, eaten)
        if volume is not None:
            volume = volume.model_copy(
                update={"ml": gramos_repartidos(volume.ml, item.split_servings, eaten)}
            )
    return _Line(
        food=food,
        grams=grams,
        measure=amount.get("measure"),
        count=count,
        quantity=_quantity(amount).said_estimated(item.estimated),
        kept=amount.get("kept"),
        package=amount.get("package"),
        ignored_measure_grams=amount.get("ignored_measure_grams"),
        measure_note=amount.get("measure_note"),
        cooking=CookingOut(
            volume=volume,
            split=split,
            weight_basis=item.weighed,
            basis_check=check,
            basis_note=basis_note(item.weighed, food) if check == "pending" else None,
        ),
    )


def _added_fat(index: int, item: ItemIn, slots: list) -> _Line | Unresolved:
    """La grasa declarada para otras líneas, validada contra ellas (`cooking`)."""
    line = slots[index]
    for target in item.fat_for:
        if not 0 <= target < len(slots) or target == index:
            raise McpRefused(
                f"fat_for of item {index} must point at other items of this call, "
                f"from 0 to {len(slots) - 1}"
            )
    pending = [t for t in item.fat_for if not isinstance(slots[t], _Line)]
    if pending:
        return Unresolved(
            text=line.food.name,
            status="fat_target_unresolved",
            hint=f"the fat is for items {pending}, which were not logged: resolve them and "
            "send the fat again with them",
        )
    try:
        fat = check_added_fat(item.fat_scope, [slots[t].food for t in item.fat_for])
    except FatRefused as refused:
        return Unresolved(text=line.food.name, status="fat_in_profile", hint=str(refused))
    if fat.estimated:
        line.quantity = line.quantity.said_estimated(True)
    line.cooking.added_fat = AddedFatOut(scope=fat.scope, for_foods=fat.for_foods, note=fat.note)
    return line


def _quantity(amount: dict) -> Quantity:
    """De dónde sale la cantidad de una línea. Sin decirlo `line_amount` (no
    debería pasar), no se sabe; una estimación nunca se pierde."""
    quantity = amount.get("quantity")
    if quantity is None:
        return Quantity(None, True if amount.get("estimated") else None)
    return quantity


def _volume_amount(ml: float, food: Food) -> dict:
    """Mililitros a gramos, sólo con una densidad documentada (#414)."""
    density = density_of(food)
    grams = gramos_de_volumen(ml, density)
    if grams is None:
        return {
            "hint": f'Fitit has no documented density for "{food.name}": it turns '
            "millilitres into grams only for cooking oils. Give the grams or a measure"
        }
    return {
        "grams": grams,
        "quantity": Quantity(DECLARED, False),
        "volume": VolumeOut(ml=ml, density_g_ml=density.g_ml, density_source=density.fuente),
    }


def _amount(item: ItemIn, heard: Heard, food: Food, user_id: int, habits) -> dict:
    """Los gramos de una línea. Sin medida, como la voz (`line_amount`). Con una
    de cocina, su tamaño estándar. Con una de casa, la tuya para este alimento;
    si aún no la hay, la que estima el chat (`measure_grams`), que queda como
    tuya y marca la entrada como estimada. Sin ninguna, no se adivina. En
    mililitros, sólo con una densidad documentada (#414)."""
    if item.ml is not None:
        return _volume_amount(item.ml, food)
    if item.measure is None:
        amount = line_amount(heard, food, user_id, habits.get(food.id))
        if item.grams is not None:
            amount.setdefault("quantity", Quantity(DECLARED, False))
        if amount.get("grams") is None and item.pieces is not None:
            # «Un yogur» sin peso por unidad: el pack dice cuántas trae (#413).
            by_units = formats.by_units(food, item.pieces)
            if by_units is not None:
                return _from_package(by_units)
        return amount
    count = item.count or 1
    label = measure_label(item.measure)
    if item.package_id is not None or formats.is_package_word(label):
        return _package_amount(item, food, user_id, label, count)
    standard = standard_measure(label)
    if standard is not None:
        return {
            "grams": gramos_de_medida(standard, count, density_of(food)),
            "measure": standard,
            "measure_count": count,
            "quantity": Quantity(STANDARD, False),
        }
    portion = portion_for(food, user_id, label)
    if portion is not None:
        # La que ya es tuya manda, y trae su incertidumbre: una que estimó el
        # chat sigue siendo estimación hasta que la confirmes (#411).
        return _kept_amount(item, food, portion, label, count)
    if item.measure_grams is not None:
        return {
            "grams": round(item.measure_grams * count, 2),
            "estimated": True,
            "quantity": Quantity("portion", True),
            "kept": KeptMeasure(label=label, grams=item.measure_grams),
        }
    return {
        "hint": f'no weight for one "{label}" of {food.name}: estimate the grams of one '
        "and pass them as measure_grams"
    }


def _package_amount(item: ItemIn, food: Food, user_id: int, label: str, count: float) -> dict:
    """«Medio bote», «una lata»: una fracción de un formato del alimento (#413).

    Sin formatos, vale tu medida de ese nombre si la tienes (es tuya). Si no,
    la línea queda pendiente: el envase de un producto no se estima, y la
    estimación del chat (`measure_grams`) no se guarda como medida tuya, que
    un formato comercial no es una medida de casa. El chat puede apuntarlo en
    gramos estimados."""
    got = formats.resolve(food, count, item.package_id)
    if isinstance(got, formats.Pending) and got.reason == formats.NO_FORMAT:
        portion = portion_for(food, user_id, label)
        if portion is not None:
            return _kept_amount(item, food, portion, label, count)
    return _from_package(got)


def _kept_amount(item: ItemIn, food: Food, portion, label: str, count: float) -> dict:
    """Los gramos con la medida que ya es tuya. Si el chat mandó otro peso para
    una (`measure_grams`), no se usa, pero se dice (decidido el 2026-12-08): el
    chat no debe creer que apuntó lo que estimó."""
    amount = {"grams": round(portion.grams * count, 2), "quantity": from_portion(portion)}
    if item.measure_grams is not None and item.measure_grams != portion.grams:
        amount["ignored_measure_grams"] = item.measure_grams
        amount["measure_note"] = (
            f'measure_grams ignored: one "{label}" of {food.name} is already the user\'s '
            f"measure, {portion.grams:g} g, and that is what is used. If the user's usual "
            f'"{label}" changed, update it with correct_measure; for a one-off different '
            "amount, give grams instead"
        )
    return amount


def _from_package(got) -> dict:
    """Lo que devuelve `packages` como la cantidad de una línea, o su pendiente."""
    if isinstance(got, formats.Pending):
        return {"pending": got}
    return {
        "grams": got.grams,
        "quantity": got.quantity,
        "package": PackageUse(
            format=PackageOut(**asdict(got.format)),
            count=got.count,
            grams_per_package=got.grams_per_package,
            basis=got.basis,
            by_units=got.by_units,
            unit_grams=got.unit_grams,
            unit_grams_declared=got.unit_grams_declared,
        ),
    }


def _option_out(option) -> PackageOption:
    return PackageOption(
        **asdict(option.format),
        grams_per_package=option.grams_per_package,
        reason=option.reason,
    )


# Lo que se le dice al chat de una línea de envase pendiente. Nunca «estímalo»
# como medida: o elige un formato, o da los gramos (con `estimated` si los estima).
_PENDING_HINTS = {
    formats.NO_FORMAT: "Fitit does not know the package of {food}: log it in grams "
    "(estimated: true if you estimate them), or, if it is the user's food, find its package "
    "on the label or the product page and save it with correct_food packages",
    formats.UNKNOWN_FORMAT: "that package_id is not a package of {food}: pick one from packages",
    formats.FORMATS_DIFFER: "{food} is sold in packages that weigh differently: ask which one "
    "and log again with its package_id",
    formats.UNKNOWN_BASIS: "the package of {food} has a net and a drained weight, and nobody "
    "said which one its figures are per: log it in grams, or say it in the app",
    formats.NO_DRAINED: "the figures of {food} are per drained product and its package has no "
    "drained weight: log it in grams",
    formats.VOLUME_ONLY: "the package of {food} is in millilitres and Fitit does not turn "
    "volume into grams: log it in grams",
    formats.UNKNOWN_NET: "Fitit does not know whether the package of {food} is grams or "
    "millilitres: log it in grams",
    formats.UNITS_DIFFER: "the packs of {food} have units of different weights: log it in "
    "grams, or as a fraction of one package with its package_id",
}


def _pick(item: ItemIn, foods: list[Food], user_id: int, habits) -> tuple:
    """Qué alimento, como la voz (`choose_food`), con la marca delante.

    La marca dicha manda, y si no hay ninguno de esa marca no se cambia por
    otro: vuelve `missing` con los que sí hay. Sin marca, si la voz duda entre
    varios, gana uno claro de tu súper (`SUPERMERCADO`: Hacendado, Eroski).
    """
    if item.brand:
        terms = brand_terms(item.brand)
        branded = [f for f in foods if any(t in (f.brand_folded or "") for t in terms)]
        status, food, candidates = choose_food(item.name, branded, user_id, habits)
        if status == "missing":
            _, other, others = choose_food(item.name, foods, user_id, habits)
            return "missing", None, others or ([other] if other else [])
        if status == "ambiguous":
            return _clear(item.name, candidates) or (status, food, candidates)
        return status, food, candidates
    status, food, candidates = choose_food(item.name, foods, user_id, habits)
    if status == "ambiguous":
        super_hits = [f for f in candidates if (f.brand_folded or "") in SUPERMERCADO]
        return _clear(item.name, super_hits) or (status, food, candidates)
    return status, food, candidates


def _clear(name: str, foods: list[Food]) -> tuple | None:
    """Uno claro entre estos (ya acotados por marca o por súper), o `None`.

    Sólo entre los que pueden ser lo pedido (`may_stand_for`, #409): un fiambre
    no se elige solo para «pollo» aunque sea el único de tu súper, y lo crudo y
    lo cocinado no se cambian cuando se dijo cuál. Los demás no desaparecen:
    vuelven como candidatos, con su estado, para que el chat pregunte."""
    wanted = requested_state(name)
    foods = [f for f in foods if may_stand_for(wanted, f)]
    if len(foods) == 1:
        return "chosen", foods[0], foods
    if foods:
        match = match_ingredient(name, foods)
        if match.status == "chosen":
            best = next(f for f in foods if f.id == match.food_id)
            return "chosen", best, [best]
    return None


# --- Corregir -------------------------------------------------------------------


async def edit(
    session: AsyncSession,
    user_id: int,
    client_id: str,
    request_id: str,
    entry_id: int,
    *,
    now: datetime,
    grams: float | None = None,
    pieces: float | None = None,
    measure_count: float | None = None,
    measure_size: str | None = None,
    estimated: bool = False,
    meal_slot: MealSlot | None = None,
    clear_meal_slot: bool = False,
    day: date | None = None,
) -> EditResult:
    """Corrige una entrada cualquiera del diario, también la apuntada en la app.

    Cambiar la cantidad reescala lo congelado (`correct`, como «Corregir»): no
    vuelve a leer el alimento. Las piezas se pesan con su peso por pieza, que no
    se inventa. Una cantidad dicha deja de ser estimada. Sólo la última semana,
    de donde está a donde va, como al apuntar.
    """
    recount = _recount_args(grams, pieces, measure_count, measure_size)
    _check_amount(grams, pieces, estimated and not recount)
    if meal_slot is not None and clear_meal_slot:
        raise McpRefused("give meal_slot or clear_meal_slot, not both")
    payload = {
        "entry_id": entry_id,
        "grams": grams,
        "pieces": pieces,
        "measure_count": measure_count,
        "measure_size": measure_size,
        "estimated": estimated,
        "meal_slot": meal_slot,
        "clear_meal_slot": clear_meal_slot,
        "day": day,
    }
    window = _EditWindow(now)

    async def work(_operation: McpOperation) -> EditResult:
        entry = await session.scalar(
            select(LogEntry)
            .where(LogEntry.id == entry_id, LogEntry.user_id == user_id)
            .with_for_update()
        )
        if entry is None:
            raise McpRefused(f"entry {entry_id} is not in this diary")
        window.check(entry.log_date)
        before = _entry_from_row(entry)
        fields = _moves(entry, meal_slot, day, window)
        if clear_meal_slot and entry.meal_slot is not None:
            fields["meal_slot"] = None
        quantity = await _new_amount(session, user_id, entry, fields, grams, pieces, recount)
        if not fields:
            raise McpRefused(
                "nothing to change: give grams, pieces, measure_count, measure_size, "
                "meal_slot, clear_meal_slot or another day"
            )
        correct(entry, fields)
        if quantity is not None:
            _mark_estimate(entry, quantity.said_estimated(estimated))
        await session.flush()
        return EditResult(
            before=before,
            entry=_entry_from_row(entry),
            day=await day_so_far(session, user_id, entry.log_date),
        )

    try:
        return await _once(
            session, user_id, client_id, "edit_entry", request_id, payload, work, EditResult
        )
    except McpRefused:
        await session.rollback()
        raise


def _recount_args(
    grams: float | None,
    pieces: float | None,
    measure_count: float | None,
    measure_size: str | None,
) -> dict:
    """Contar la entrada en su propia medida (#475): lo que se cambia de ella."""
    recount = {
        k: v
        for k, v in (("measure_count", measure_count), ("measure_size", measure_size))
        if v is not None
    }
    if recount and (grams is not None or pieces is not None):
        raise McpRefused("give grams, pieces or measure_count/measure_size: only one amount")
    return recount


async def _new_amount(
    session, user_id: int, entry: LogEntry, fields: dict, grams, pieces, recount: dict
) -> Quantity | None:
    """Pone en `fields` la cantidad nueva, si la hay, y devuelve de dónde sale
    (`None` si la cantidad no cambia). Contada en su medida, la medida es la
    misma y su peso sale de donde salía: sólo el recuento lo dice el chat."""
    if grams is not None:
        fields["grams"] = grams
        return Quantity(DECLARED, False)
    if pieces is not None:
        fields["grams"], quantity = await _weigh_pieces(session, user_id, entry, pieces)
        return quantity
    if recount:
        if entry.measure is None:
            raise McpRefused(
                f"entry {entry.id} was weighed in grams and has no measure to count: give grams"
            )
        fields.update(recount)
        return Quantity(entry.quantity_source, entry.quantity_estimated)
    return None


def _check_amount(grams: float | None, pieces: float | None, estimated: bool) -> None:
    if grams is not None and pieces is not None:
        raise McpRefused("give grams or pieces, not both")
    if estimated and grams is None and pieces is None:
        raise McpRefused("estimated needs grams or pieces: the amount you estimated")


class _EditWindow:
    """La última semana, como al apuntar: de donde está la entrada a donde va."""

    def __init__(self, now: datetime):
        self.now = now
        self.today = food_log_date(now)
        self.oldest = self.today - timedelta(days=MAX_DAYS_BACK)

    def check(self, day: date) -> None:
        if not self.oldest <= day <= self.today:
            raise McpRefused(
                f"can only correct entries from {MAX_DAYS_BACK} days ago to today "
                f"({self.today.isoformat()}); older ones are corrected in the app"
            )


def _moves(entry: LogEntry, meal_slot, day: date | None, window: _EditWindow) -> dict:
    """Lo que cambia de sitio: la comida y el día (al mediodía de otro día)."""
    fields: dict = {}
    if meal_slot is not None and meal_slot != entry.meal_slot:
        fields["meal_slot"] = meal_slot
    if day is not None and day != entry.log_date:
        window.check(day)
        fields["logged_at"] = moment_for(day, window.now)
    return fields


def _mark_estimate(entry: LogEntry, quantity: Quantity) -> None:
    """Una cantidad que dijiste ya no es una estimación; una que el chat estima,
    sí. El origen de lo demás no cambia. Corregir una entrada no confirma la
    medida de la que salió: eso es otro acto (`mark_portion_confirmed`)."""
    if entry.entry_source == "estimated" and not quantity.estimated:
        entry.entry_source = "mcp" if entry.mcp_operation_id else "manual"
    stamp(entry, quantity)


async def _weigh_pieces(
    session, user_id: int, entry: LogEntry, pieces: float
) -> tuple[float, Quantity]:
    """Los gramos de esas piezas, con el peso por pieza del alimento (el tuyo antes
    que el del catálogo, como la voz). Sin peso por pieza no se adivina."""
    food = None
    if entry.food_id is not None:
        food = await session.scalar(
            select(Food).options(selectinload(Food.portions)).where(Food.id == entry.food_id)
        )
    name = food.name if food else entry.food_name_snapshot
    if food is not None:
        heard = Heard(text=name, name=name, quantity=pieces, unit=None)
        amount = line_amount(heard, food, user_id, None)
        if amount.get("grams") is not None:
            return amount["grams"], _quantity(amount)
    raise McpRefused(f'no weight per piece for "{name}": give the grams')


# --- Dar de alta ----------------------------------------------------------------


SourceKind = Literal["label", "brand", "supermarket"]

# Los agregadores de calorías: cifras que alguien copió de algún sitio, sin decir
# de cuál, y que el chat encuentra antes que la web de la marca. Valen más las del
# producto (2026-12-06). No es una lista completa: es la que aparece.
AGGREGATORS = (
    "fatsecret.",
    "myfitnesspal.",
    "nutritionix.",
    "cronometer.",
    "yazio.",
    "lose it",
    "loseit.",
    "fddb.",
    "calorieking.",
    "nutritionvalue.",
    "carbmanager.",
)


class NewFood(BaseModel):
    """Un alimento que Fitit no tiene: por su código de barras, o con las cifras
    por 100 g y de dónde salen."""

    name: str = Field(min_length=1, max_length=160)
    brand: str | None = Field(default=None, min_length=1, max_length=120)
    barcode: str | None = Field(default=None, min_length=1, max_length=20)
    kcal_100g: float | None = Field(default=None, ge=0, le=1000)
    protein_100g: float | None = Field(default=None, ge=0, le=100)
    fat_100g: float | None = Field(default=None, ge=0, le=100)
    carbs_100g: float | None = Field(default=None, ge=0, le=100)
    fiber_100g: float | None = Field(default=None, ge=0, le=100)
    piece_grams: float | None = Field(default=None, gt=0, le=5000)
    # Los gramos de un envase tal como se vende, para la lista de la compra.
    # Con código y OFF que lo dice en gramos, manda el de OFF (`_from_barcode`).
    package_grams: float | None = Field(
        default=None, gt=0, le=openfoodfacts.PACKAGE_MAX_GRAMS
    )
    # El resto del formato (#413): el peso escurrido de la etiqueta, cuántas
    # unidades trae, y a qué peso van las cifras por 100 g ('net' o 'drained').
    drained_grams: float | None = Field(
        default=None, gt=0, le=openfoodfacts.PACKAGE_MAX_GRAMS
    )
    package_units: int | None = Field(default=None, ge=1, le=100)
    package_basis: PackageBasis | None = None
    source: str | None = Field(default=None, min_length=1, max_length=300)
    # Qué clase de fuente es: la etiqueta, la web de la marca o la del súper.
    # Con código y ficha de OFF lo pone Fitit ('off').
    source_kind: SourceKind | None = None
    # El chat enseñó las cifras y su fuente y el usuario dijo que sí: ya está
    # revisado y entra como cualquier alimento tuyo (docs/mcp-diseno.md §8).
    user_confirmed: bool = False
    # La identidad de producto (docs/identidad-producto.md), sólo si la dice el
    # envase o el usuario: quién lo fabrica, qué súper lo vende, la variante
    # («con fresa», «finas lonchas») y el estado. Nada se adivina.
    manufacturer: str | None = Field(default=None, min_length=1, max_length=120)
    retailer: str | None = Field(default=None, min_length=1, max_length=60)
    variant: str | None = Field(default=None, min_length=1, max_length=120)
    state: FoodState | None = None
    # Si las cifras son por 100 g o por 100 ml (#412). Con código y ficha de
    # OFF lo pone Fitit.
    per: NutrientBasis | None = None

    def own_figures(self) -> bool:
        return any(
            v is not None
            for v in (
                self.kcal_100g,
                self.protein_100g,
                self.fat_100g,
                self.carbs_100g,
                self.fiber_100g,
            )
        )


FIGURES = ("kcal_100g", "protein_100g", "fat_100g", "carbs_100g", "fiber_100g")


async def create(
    session: AsyncSession, user_id: int, client_id: str, request_id: str, new: NewFood
) -> CreatedFood:
    """Da de alta, por la puerta de `POST /foods` (`add_food`), un alimento que
    no tienes.

    Con código de barras, las cifras las pone Open Food Facts y no el chat, como
    al escanearlo en la app: es dato identificado y entra revisado sin pedir el
    «vale» (CLAUDE.md). Si OFF no lo tiene, el chat trae las de la etiqueta y el
    código se guarda igual, para que escanearlo luego encuentre este alimento.

    Sin código, las cifras las buscó el chat, con su fuente: si lo confirmaste
    en el chat entra revisado; si no, provisional. Fitit no se inventa cifras,
    sólo comprueba que las kcal cuadran con los macros y que no lo tienes ya."""
    code = _barcode(new.barcode) if new.barcode is not None else None
    _check_figures(new, code)

    async def work(operation: McpOperation) -> CreatedFood:
        figures = {k: getattr(new, k) for k in FIGURES}
        brand, source, reviewed = new.brand, new.source, new.user_confirmed
        kind, package, per = new.source_kind, _chat_package(new), new.per
        if code is not None:
            off = await _from_barcode(session, user_id, code, new)
            if off is not None:
                figures, brand, source, reviewed, package, per = off
                kind = "off"

        same = await _same_product(session, user_id, new, brand)
        if same is not None:
            raise McpRefused(
                f'"{same.name}" already exists as food_id {same.id}: log it with that id'
            )
        portions = [PortionIn(label=UNIDAD, grams=new.piece_grams)] if new.piece_grams else []
        payload = FoodIn(
            name=new.name,
            brand=brand,
            barcode=code,
            portions=portions,
            package_grams=package.net_quantity if package and package.net_unit == "g" else None,
            packages=[package] if package else [],
            package_basis=new.package_basis,
            manufacturer=new.manufacturer,
            retailer=new.retailer,
            variant=new.variant,
            state=new.state,
            nutrient_basis=per,
            **figures,
        )
        food = await add_food(
            session,
            user_id,
            payload,
            source_note=source,
            source_kind=kind,
            mcp_operation_id=operation.id,
            reviewed=reviewed,
        )
        return CreatedFood(
            id=food.id,
            name=food.name,
            brand=food.brand,
            provisional=food.needs_review,
            kcal_100g=food.kcal_100g,
            protein_100g=food.protein_100g,
            fat_100g=food.fat_100g,
            carbs_100g=food.carbs_100g,
            fiber_100g=food.fiber_100g,
            portions=[Portion(label=p.label, grams=p.grams) for p in portions],
            source=source,
            package_grams=food.package_grams,
            provenance=provenance_out(food),
            packages=packages_out(food),
            package_basis=food.package_basis,
        )

    try:
        return await _once(
            session,
            user_id,
            client_id,
            "create_food",
            request_id,
            new.model_dump(),
            work,
            CreatedFood,
        )
    except McpRefused:
        await session.rollback()
        raise


async def _same_product(session: AsyncSession, user_id: int, new: NewFood, brand: str | None):
    """Uno que ya tienes (o el catálogo) con la misma identidad: nombre, marca,
    variante y estado (`identity_key`). Otra variante u otro estado es otro
    producto y sí se da de alta (#409)."""
    candidates = await session.scalars(
        select(Food).where(
            visible_foods(user_id),
            Food.name_folded == fold_exercise_name(new.name),
            Food.brand_folded.is_(None)
            if brand is None
            else Food.brand_folded == fold_exercise_name(brand),
        )
    )
    probe = Food(
        name=new.name,
        name_folded=fold_exercise_name(new.name),
        brand=brand,
        brand_folded=fold_exercise_name(brand) if brand else None,
        variant=new.variant,
        state=new.state,
    )
    return next((f for f in candidates if same_identity(f, probe)), None)


def _check_figures(new: NewFood, code: str | None) -> None:
    """Lo que se puede decidir sin base ni red: cifras con su fuente y kcal que
    cuadran con los macros. Sin código ni cifras no hay de dónde sacarlas."""
    if not new.own_figures():
        if code is None:
            raise McpRefused(_needs_figures(None))
        return
    if new.kcal_100g is None or new.source is None:
        raise McpRefused(_needs_figures(code))
    if new.source_kind is None:
        raise McpRefused(
            'say what kind of source the figures come from in source_kind: "label" (the '
            'product label), "brand" (the brand\'s website) or "supermarket" (the '
            "supermarket's website)"
        )
    _check_source_and_kcal(new.source, {k: getattr(new, k) for k in FIGURES}, new.per)


def _check_source_and_kcal(source: str, figures: dict, basis: str | None = None) -> None:
    """Lo común a dar de alta y corregir: ni un agregador de calorías como
    fuente, ni cifras que no caben en 100 g, ni kcal que no cuadran con los
    macros."""
    if any(site in source.lower() for site in AGGREGATORS):
        raise McpRefused(
            "calorie-counting sites are not a source: take the figures from the barcode "
            "(find_barcode), the product label or the brand's or supermarket's website"
        )
    _check_possible(figures, basis)
    mismatch = kcal_disagreement(*(figures[k] for k in FIGURES))
    if mismatch is not None:
        declared, computed = mismatch
        raise McpRefused(
            f"{declared:g} kcal do not match the macros ({computed:g} kcal from protein, "
            "fat and carbs): check the source per 100 g"
        )


def _check_possible(figures: dict, basis: str | None) -> None:
    """Lo que no cabe en 100 g no es un alimento raro: es una cifra mal leída
    (`nutrition.grams_beyond_100`, la misma comprobación que la app)."""
    beyond = grams_beyond_100(
        figures.get("protein_100g"),
        figures.get("fat_100g"),
        figures.get("carbs_100g"),
        figures.get("fiber_100g"),
        basis=basis,
    )
    if beyond is not None:
        raise McpRefused(
            f"protein, fat, carbs and fibre add up to {beyond:g} g: they do not fit in "
            "100 g. Check the source per 100 g"
        )


async def _from_barcode(session: AsyncSession, user_id: int, code: str, new: NewFood):
    """Las cifras de OFF para ese código, como (cifras, marca, fuente, revisado,
    envase, base), o `None` si OFF no las da y valen las de la etiqueta que trajo
    el chat (con su envase)."""
    known = await known_barcode(session, user_id, code)
    if known is not None:
        raise McpRefused(
            f'barcode {code} is already "{known.name}", food_id {known.id}: log it with that id'
        )
    read = await _ask_off(code)
    if isinstance(read, BarcodeFound):
        if new.own_figures():
            return None
        why = f" ({read.reason})" if read.reason else ""
        raise McpRefused(
            f"Open Food Facts has no usable figures for barcode {code}{why}: read the label "
            "— ask the user for a photo of it — and create the food with its figures, "
            'source "product label" and this barcode'
        )
    if new.own_figures():
        raise McpRefused(
            f"the figures for barcode {code} come from Open Food Facts, not from the chat: "
            "create it again without kcal_100g or the other figures"
        )
    n = read.nutrients
    figures = {f"{k}_100g": n[k] for k in ("kcal", "protein", "fat", "carbs", "fiber")}
    # OFF lo rellena cualquiera: una ficha cuyas cifras no caben en 100 g no se
    # guarda como identificada. Que el chat lea la etiqueta.
    try:
        _check_possible(figures, read.per)
    except McpRefused as impossible:
        raise McpRefused(
            f"Open Food Facts' figures for barcode {code} are wrong ({impossible}): read "
            "the label instead"
        ) from None
    # El envase de OFF gana al del chat, por lo mismo que sus cifras: es dato
    # identificado. Pero no se rechaza el del chat como se rechazan sus cifras
    # —no hay nada que corregir, sólo un dato de sobra—, y cuando OFF no lo da
    # en gramos («1 L», nada) vale el que el chat dijo («una lata de 80 g»).
    # El formato entero sale de la misma ficha (#413): neto, escurrido y unidades
    # de su `quantity`, con fuente 'off'. Mezclar el neto de OFF con un escurrido
    # que dijo el chat sería juntar dos envases que quizá no son el mismo.
    if read.package_grams is not None:
        package = _package_in(
            net=read.package_grams,
            drained=read.drained_grams,
            units=read.package_units,
            source="off",
            confirmed=None,
        )
    else:
        package = _chat_package(new)
    return figures, new.brand or read.brand, f"Open Food Facts, EAN {code}", True, package, read.per


def _chat_package(new: NewFood) -> PackageIn | None:
    """El formato que dijo el chat, con la fuente de sus cifras. Confirmado si el
    usuario dio su «vale» a lo que el chat le enseñó."""
    return _package_in(
        net=new.package_grams,
        drained=new.drained_grams,
        units=new.package_units,
        source=new.source_kind,
        confirmed=True if new.user_confirmed else None,
    )


def _package_in(*, net, drained, units, source, confirmed) -> PackageIn | None:
    if net is None and drained is None and units is None:
        return None
    try:
        return PackageIn(
            net_quantity=net,
            net_unit="g" if net is not None else None,
            drained_grams=drained,
            units=units,
            source=source,
            confirmed=confirmed,
        )
    except ValidationError as exc:
        raise McpRefused(
            f"that package does not add up ({exc.errors()[0]['msg']}): check the label"
        ) from None


def _needs_figures(code: str | None) -> str:
    if code is None:
        return (
            "give kcal_100g and their source, or the barcode: without a barcode Fitit "
            "needs the figures from the label or the brand's website"
        )
    return "with figures, give kcal_100g and their source too"


# --- Corregir -------------------------------------------------------------------
# Decidido el 2026-12-06: cuando las cifras de un alimento tuyo están mal, el
# chat lo corrige por la puerta de «Corregir» en la app (`fix_food`, la de
# `PATCH /foods/{id}`), no da de alta otro igual. Mismas reglas que allí: sólo
# lo tuyo; un provisional rehace todas sus entradas y uno revisado deja el
# diario congelado (CLAUDE.md, «`log_entries` congela»).


class FoodCard(BaseModel):
    """Un alimento tuyo: sus cifras por 100 g y de dónde salen."""

    id: int
    name: str
    brand: str | None
    barcode: str | None
    provisional: bool
    kcal_100g: float | None
    protein_100g: float | None
    fat_100g: float | None
    carbs_100g: float | None
    fiber_100g: float | None
    source: str | None
    source_kind: str | None
    identity: ProductIdentity | None = None
    provenance: NutrientProvenance | None = None
    # Cómo se vende (#417): sus formatos, con `id`, y a qué peso van las cifras.
    packages: list[PackageOut] = Field(default_factory=list)
    package_basis: PackageBasis | None = None


class CorrectedFood(BaseModel):
    """El alimento como era (`before`) y como queda (`food`). `redone_entries`:
    cuántas entradas del diario se rehicieron con las cifras nuevas, sólo de un
    provisional, que nunca tuvo cifras ciertas; `null` es que lo ya apuntado
    conserva las suyas."""

    before: FoodCard
    food: FoodCard
    redone_entries: int | None


class FoodFix(BaseModel):
    """Lo que cambia de un alimento tuyo. Lo que no se dice se queda como está."""

    name: str | None = Field(default=None, min_length=1, max_length=160)
    brand: str | None = Field(default=None, min_length=1, max_length=120)
    barcode: str | None = Field(default=None, min_length=1, max_length=20)
    kcal_100g: float | None = Field(default=None, ge=0, le=1000)
    protein_100g: float | None = Field(default=None, ge=0, le=100)
    fat_100g: float | None = Field(default=None, ge=0, le=100)
    carbs_100g: float | None = Field(default=None, ge=0, le=100)
    fiber_100g: float | None = Field(default=None, ge=0, le=100)
    source: str | None = Field(default=None, min_length=1, max_length=300)
    source_kind: SourceKind | None = None
    # La identidad (docs/identidad-producto.md) y la base de las cifras (#412),
    # por la misma puerta que «Corregir» en la app.
    manufacturer: str | None = Field(default=None, min_length=1, max_length=120)
    retailer: str | None = Field(default=None, min_length=1, max_length=60)
    variant: str | None = Field(default=None, min_length=1, max_length=120)
    state: FoodState | None = None
    per: NutrientBasis | None = None
    # Los formatos (#417): se añaden o actualizan (`packages`, por `id`), se
    # quitan sólo por `id` (`remove_package_ids`) y se sustituyen sólo con
    # `replace_packages`. Omitidos, no cambian.
    packages: list[PackageChange] | None = Field(default=None, max_length=8)
    remove_package_ids: list[int] | None = Field(default=None, max_length=8)
    replace_packages: bool = False
    package_basis: PackageBasis | None = None

    def figures(self) -> dict:
        return {k: getattr(self, k) for k in FIGURES if getattr(self, k) is not None}


def _card(food: Food) -> FoodCard:
    return FoodCard(
        id=food.id,
        name=food.name,
        brand=food.brand,
        barcode=food.barcode,
        provisional=food.needs_review,
        **{k: getattr(food, k) for k in FIGURES},
        source=food.source_note,
        source_kind=food.source_kind,
        identity=identity_out(food),
        provenance=provenance_out(food),
        packages=packages_out(food),
        package_basis=food.package_basis,
    )


def _package_edit(fix: FoodFix) -> PackageEdit | None:
    """Lo que el chat pide de los formatos, o `None` si no dice nada de ellos.
    Un formato nuevo lleva su fuente: Fitit no se inventa envases (#417)."""
    if (
        fix.packages is None
        and not fix.remove_package_ids
        and not fix.replace_packages
        and fix.package_basis is None
    ):
        return None
    for change in fix.packages or []:
        if (change.id is None or fix.replace_packages) and change.source is None:
            raise McpRefused(
                "a new package needs its source: \"label\", \"brand\", \"supermarket\" or "
                "\"off\", and where you read it in reference. Never a package you guessed"
            )
    return PackageEdit(
        changes=fix.packages or [],
        remove=fix.remove_package_ids or [],
        replace=fix.replace_packages,
    )


def _patch_of(fix: FoodFix) -> dict:
    """Los campos de `FoodPatch` que pide el chat: lo que dijo, nada más."""
    identity = {"name", "brand", "manufacturer", "retailer", "variant", "state"}
    changes = {k: v for k, v in fix.model_dump(include=identity).items() if v}
    if fix.barcode is not None:
        changes["barcode"] = _barcode(fix.barcode)
    if fix.per is not None:
        changes["nutrient_basis"] = fix.per
    if fix.package_basis is not None:
        changes["package_basis"] = fix.package_basis
    return changes | fix.figures()


async def correct_food(
    session: AsyncSession,
    user_id: int,
    client_id: str,
    request_id: str,
    food_id: int,
    fix: FoodFix,
) -> CorrectedFood:
    """Corrige un alimento tuyo por la puerta de «Corregir» (`fix_food`).

    Cifras nuevas, con su fuente y las mismas comprobaciones que al darlo de
    alta: kcal que cuadran con los macros —los que cambian junto con los que
    ya tenía— y nunca un agregador de calorías. El nombre, la marca o el
    código solos no piden fuente: no son cifras."""
    changes = _patch_of(fix)
    edit = _package_edit(fix)
    if not changes and edit is None:
        raise McpRefused(
            "say what to correct: name, brand, manufacturer, retailer, variant, state, "
            "barcode, per, the figures per 100 g or the packages"
        )

    async def work(operation: McpOperation) -> CorrectedFood:
        food = await _own_food(session, user_id, food_id)
        before = _card(food)
        _check_fix(fix, food)
        has_figures = bool(fix.figures())
        try:
            redone = await fix_food(
                session,
                user_id,
                food,
                FoodPatch(**changes),
                source_note=fix.source if has_figures else None,
                source_kind=fix.source_kind if has_figures else None,
                mcp_operation_id=operation.id,
                package_edit=edit,
            )
        except BadPackages as bad:
            raise McpRefused(str(bad)) from None
        except ImpossibleFigures as impossible:
            raise McpRefused(
                f"protein, fat, carbs and fibre add up to {impossible.grams:g} g: they do not "
                "fit in 100 g. Check the source per 100 g"
            ) from None
        except SameProduct as same:
            raise McpRefused(
                f'"{same.food.name}" already exists as food_id {same.food.id} with the same '
                "name, brand, variant and state: log or correct that one instead"
            ) from None
        except HTTPException as taken:
            raise McpRefused(_barcode_taken(changes["barcode"], taken.detail)) from None
        await session.flush()
        return CorrectedFood(before=before, food=_card(food), redone_entries=redone)

    try:
        return await _once(
            session,
            user_id,
            client_id,
            "correct_food",
            request_id,
            {"food_id": food_id, **fix.model_dump()},
            work,
            CorrectedFood,
        )
    except McpRefused:
        await session.rollback()
        raise


async def _own_food(session: AsyncSession, user_id: int, food_id: int) -> Food:
    """El alimento, si es tuyo. El catálogo compartido se lee, no se corrige."""
    food = await session.scalar(
        select(Food)
        .options(selectinload(Food.portions))
        .where(Food.id == food_id, visible_foods(user_id))
    )
    if food is None:
        raise McpRefused(f"food_id {food_id} is not one of the user's foods: find it with search_foods")
    if food.user_id != user_id:
        raise McpRefused(
            f'"{food.name}" (food_id {food_id}) is in the shared catalogue, which cannot be '
            "corrected: only the user's own foods can be corrected"
        )
    return food


# --- Corregir una medida de casa (#410) ------------------------------------------
# «Mi cuenco es de 350 g» corrige la medida; «hoy el cuenco iba más lleno» no:
# eso se apunta en gramos esa vez. Ni una cosa ni la otra mueven lo apuntado.


class CorrectedMeasure(BaseModel):
    """Tu medida de un alimento antes y después. `before`: lo que pesaba la tuya
    (`null`: no la tenías). `grams`: lo que pesa ahora una para ti, tuya
    (`mine`) o, si la olvidaste, la del alimento; `null` es que Fitit no sabe lo
    que pesa y la próxima vez hay que estimarla (`measure_grams`)."""

    food_id: int
    food: str
    measure: str
    before: float | None
    grams: float | None
    mine: bool


async def correct_measure(
    session: AsyncSession,
    user_id: int,
    client_id: str,
    request_id: str,
    food_id: int,
    measure: str,
    *,
    grams: float | None,
    forget: bool,
) -> CorrectedMeasure:
    """Corrige (`grams`) u olvida (`forget`) tu medida de casa de un alimento,
    por las mismas funciones que la app (`app/my_measures.py`)."""
    if (grams is None) == (not forget):
        raise McpRefused("give the new grams of one measure, or forget: true, not both")
    label = measure_label(measure)
    if standard_measure(label) is not None:
        raise McpRefused(
            f'"{label}" has a standard size, the same for every food: it is not '
            "the user's to correct"
        )

    async def work(operation: McpOperation) -> CorrectedMeasure:
        food = await session.scalar(
            select(Food)
            .options(selectinload(Food.portions))
            .where(Food.id == food_id, visible_foods(user_id))
        )
        if food is None:
            raise McpRefused(
                f"food_id {food_id} is not a food the user can see: find it with search_foods"
            )
        if forget:
            change = reset_user_portion(session, food, user_id, label)
        else:
            change = set_user_portion(session, food, user_id, label, grams)
        await session.flush()
        now = portion_for(food, user_id, label)
        return CorrectedMeasure(
            food_id=food.id,
            food=food.name,
            measure=label,
            before=change.before,
            grams=now.grams if now is not None else None,
            mine=now is not None and now.user_id == user_id,
        )

    try:
        return await _once(
            session,
            user_id,
            client_id,
            "correct_measure",
            request_id,
            {"food_id": food_id, "measure": label, "grams": grams, "forget": forget},
            work,
            CorrectedMeasure,
        )
    except McpRefused:
        await session.rollback()
        raise


def _check_fix(fix: FoodFix, food: Food) -> None:
    """Lo mismo que `_check_figures` al dar de alta, sobre cómo quedaría."""
    if not fix.figures():
        return
    if fix.source is None or fix.source_kind is None:
        raise McpRefused(
            "with new figures, give their source and its kind in source_kind: "
            '"label" (the product label), "brand" (the brand\'s website) or '
            '"supermarket" (the supermarket\'s website)'
        )
    # Las kcal se comparan con los macros como quedarían: los que cambian y los
    # que ya tenía.
    _check_source_and_kcal(
        fix.source,
        {k: getattr(food, k) for k in FIGURES} | fix.figures(),
        fix.per or food.nutrient_basis,
    )


def _barcode_taken(code: str, detail) -> str:
    """El 409 de `fix_food`, dicho al chat: qué alimento tuyo ya lleva ese código."""
    clash = detail["food"]
    return (
        f'barcode {code} is already "{clash["name"]}", food_id {clash["id"]}: '
        "that is the food to correct or log, not this one"
    )


# --- El peso --------------------------------------------------------------------


class WeightOut(BaseModel):
    """La pesada apuntada y la tendencia que sale con ella (`app/weight.py`).
    `trend_kg` nulo es que aún no hay tendencia, no que sea esta pesada."""

    measured_on: date
    kg: float
    trend_kg: float | None
    weigh_ins: int


async def log_weight(
    session: AsyncSession,
    user_id: int,
    client_id: str,
    request_id: str,
    kg: float,
    *,
    today: date,
    day: date | None = None,
) -> WeightOut:
    """La pesada del día, como `POST /body-weight`: una por día, y la segunda la
    corrige. Sólo la última semana, como la comida."""
    measured_on = day or today
    if not today - timedelta(days=MAX_DAYS_BACK) <= measured_on <= today:
        raise McpRefused(
            f"can only log a weight from {MAX_DAYS_BACK} days ago to today "
            f"({today.isoformat()})"
        )
    if not MIN_KG <= kg <= MAX_KG:
        raise McpRefused(f"a body weight is between {MIN_KG:g} and {MAX_KG:g} kg")

    async def work(_operation: McpOperation) -> WeightOut:
        row = await session.scalar(
            select(BodyWeight).where(
                BodyWeight.user_id == user_id, BodyWeight.measured_on == measured_on
            )
        )
        if row is None:
            session.add(BodyWeight(user_id=user_id, measured_on=measured_on, kg=kg))
        else:
            row.kg = kg
        await session.flush()
        rows = (
            await session.execute(
                select(BodyWeight.measured_on, BodyWeight.kg)
                .where(BodyWeight.user_id == user_id)
                .order_by(BodyWeight.measured_on.desc())
            )
        ).all()
        trend = tendencia([(d, w) for d, w in rows])
        return WeightOut(
            measured_on=measured_on, kg=kg, trend_kg=trend.kg, weigh_ins=trend.pesadas
        )

    try:
        return await _once(
            session,
            user_id,
            client_id,
            "log_weight",
            request_id,
            {"kg": kg, "day": day},
            work,
            WeightOut,
        )
    except McpRefused:
        await session.rollback()
        raise


# --- Deshacer -------------------------------------------------------------------


async def undo(
    session: AsyncSession, user_id: int, client_id: str, request_id: str, entry_ids: list[int]
) -> UndoResult:
    payload = {"entry_ids": sorted(set(entry_ids))}

    async def work(_operation: McpOperation) -> UndoResult:
        rows = (
            (
                await session.execute(
                    select(LogEntry)
                    .join(McpOperation, McpOperation.id == LogEntry.mcp_operation_id)
                    .where(
                        LogEntry.id.in_(payload["entry_ids"]),
                        LogEntry.user_id == user_id,
                        McpOperation.user_id == user_id,
                        McpOperation.client_id == client_id,
                    )
                )
            )
            .scalars()
            .all()
        )
        foreign = sorted(set(payload["entry_ids"]) - {r.id for r in rows})
        if foreign:
            raise McpRefused(
                f"can only undo what this chat logged; entries {foreign} were not logged by it "
                "(or are already undone)"
            )
        # Todas las comidas del lote, de una vez y en orden, antes de borrar
        # ninguna: bloquearlas según se recorren dejaba a dos lotes esperándose.
        await lock_plan_meals(session, user_id, list(rows))
        for entry in rows:
            await remove_entry(session, entry, user_id)
        return UndoResult(undone=payload["entry_ids"])

    try:
        return await _once(
            session, user_id, client_id, "undo_entries", request_id, payload, work, UndoResult
        )
    except McpRefused:
        await session.rollback()
        raise


# --- Mejoras --------------------------------------------------------------------


def _fingerprint(kind: str, tool: str, text: str) -> str:
    folded = re.sub(r"\s+", " ", fold_exercise_name(text)).strip()
    return hashlib.sha256(f"{kind}|{tool}|{folded}".encode()).hexdigest()


async def purge_feedback(session: AsyncSession, user_id: int) -> None:
    """Borra lo evaluado hace más de 90 días. Una vez por llamada, y saltando lo
    que otra llamada tenga bloqueado (`SKIP LOCKED`): purgar no espera a nadie
    ni se cruza con otra purga; lo que quede se borra la próxima vez."""
    expired = (
        select(McpFeedback.id)
        .where(
            McpFeedback.user_id == user_id,
            McpFeedback.status.in_(CLOSED),
            McpFeedback.resolved_at < datetime.now(UTC) - FEEDBACK_RETENTION,
        )
        .order_by(McpFeedback.id)
        .with_for_update(skip_locked=True)
    )
    ids = list(await session.scalars(expired))
    if ids:
        await session.execute(delete(McpFeedback).where(McpFeedback.id.in_(ids)))


async def record_feedback(
    session: AsyncSession,
    user_id: int,
    client_id: str,
    *,
    kind: str,
    tool: str,
    intent: str,
    detail: str | None = None,
    example: str | None = None,
    attempt_id: str | None = None,
) -> McpFeedback:
    """Guarda un tropiezo o una idea. Si ya hay uno abierto igual, lo cuenta otra vez.

    Igual es la misma clase, la misma herramienta y el mismo texto clave (lo
    que se quería, o el detalle de una señal), sin mayúsculas ni espacios de
    más. Quien la llame varias veces en una transacción lo hace en orden de
    huella. Sin commit; la purga va aparte (`purge_feedback`).
    """
    now = datetime.now(UTC)
    fingerprint = _fingerprint(kind, tool, detail if kind == "signal" else intent)
    bumped = await _bump(session, user_id, fingerprint, now)
    if bumped is not None:
        # La última traza es la que se mira: la de la vez que se repitió.
        bumped.attempt_id = attempt_id or bumped.attempt_id
        return bumped
    note = McpFeedback(
        attempt_id=attempt_id,
        user_id=user_id,
        client_id=client_id,
        kind=kind,
        tool=tool,
        intent=intent,
        detail=detail,
        example=example,
        fingerprint=fingerprint,
        occurrences=1,
        created_at=now,
        last_seen_at=now,
        status="new",
    )
    try:
        async with session.begin_nested():
            session.add(note)
    except IntegrityError:
        # Otra llamada abrió el mismo incidente entre el `_bump` y este insert:
        # el índice único (`uq_mcp_feedback_open_incident`) lo ha parado, y
        # esta ocurrencia se suma a la suya.
        bumped = await _bump(session, user_id, fingerprint, now)
        if bumped is None:  # pragma: no cover - otro choque, no el del incidente: que suba
            raise
        return bumped
    return note


async def _bump(session: AsyncSession, user_id: int, fingerprint: str, now: datetime):
    """Suma una ocurrencia al incidente abierto, en una sola sentencia (dos a la
    vez no se pisan el recuento). Devuelve la fila, o `None` si no hay abierto."""
    note_id = await session.scalar(
        update(McpFeedback)
        .where(
            McpFeedback.user_id == user_id,
            McpFeedback.fingerprint == fingerprint,
            McpFeedback.status.in_(OPEN),
        )
        .values(occurrences=McpFeedback.occurrences + 1, last_seen_at=now)
        .returning(McpFeedback.id)
    )
    if note_id is None:
        return None
    return await session.get(McpFeedback, note_id, populate_existing=True)
