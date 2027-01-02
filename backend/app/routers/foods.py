"""The food catalogue: finding a food, and adding one nobody has.

Two kinds of row live in `foods`. The shared catalogue (CIQUAL, later Open Food
Facts) has `user_id = NULL` and is read-only from here — it is measurements, not
belongings. Anything you typed yourself carries your id and is yours to correct.
Search reads both; writes only ever touch yours.
"""

import json
import logging
from datetime import UTC, date, timedelta
from time import perf_counter
from typing import Literal, get_args

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from ..repeated import most_repeated as _most_repeated
from ..auth import get_current_user
from ..config import settings
from ..db import get_session
from ..favorites import favorite_food_ids, mark_food, unmark_food
from ..food_groups import FAMILIAS
from ..toma import leer_tomas
from ..gemini import LabelUnreadable, read_label
from ..llm_quota import spend_llm_call
from ..label import ColumnRefused, read_from_payload
from ..openfoodfacts import (
    NotFound,
    Unreachable,
    Unusable,
    fetch,
    looks_like_a_barcode,
    read_product,
)
from ..food_provenance import proposal, record_change, snapshot, verify
from ..models import Food, FoodChange, FoodPackage, LogEntry, Portion, visible_foods
from ..my_measures import reset_user_portion, set_user_portion
from ..naming import fold_exercise_name as fold
from ..nutrition import NUTRIENTS, grams_beyond_100, kcal_disagreement, macros_de
from .. import food_search

# Lo de buscar vive en `app/food_search.py`, compartido con el chat; estos
# nombres se siguen importando desde aquí (`scripts/check_catalogue.py`).
from ..food_search import (  # noqa: F401
    CANDIDATE_LIMIT,
    SEARCH_LIMIT,
    _completitud,
    _rank,
    _sin_repetidos,
    search_stmt,
)
from ..packages import SOURCES
from ..product_identity import gtin_forms, same_identity
from ..recompute import rehacer_entradas
from ..refuse import nutrientes_de_lo_pesado, referencia
from ..schemas import MealSlot
from ..schemas import (
    BarcodeLookupOut,
    BarcodeClash,
    BarcodeTaken,
    BarcodeTakenError,
    BoneReferenceOut,
    FoodChangeOut,
    KcalMismatch,
    FoodIn,
    FoodOut,
    FoodPatch,
    FrequentFoodOut,
    UsualAmountOut,
    LabelReadOut,
    MyPortionIn,
    PackageEdit,
    PackageIn,
    PortionOut,
)
from ..serialization import provenance_out, to_food_out

router = APIRouter(prefix="/foods", tags=["foods"])

# Una foto de móvil ronda el megabyte. Ocho es sitio de sobra para la que venga
# sin encoger, y un techo que impide que una subida rara ocupe la memoria del
# proceso mientras se descodifica.
MAX_PHOTO_BYTES = 8 * 1024 * 1024

UNKNOWN_NUTRIENTS = dict.fromkeys(NUTRIENTS)

# La única parte de la app que llama a un tercero mientras alguien espera, y por
# tanto la única que puede fallar por motivos que no están en el código. Sin una
# línea por lectura, «no he podido leer la etiqueta» es indistinguible en los
# logs de «no había clave», de «Google devolvió 503» y de «se acabó la cuota» —
# y averiguar cuál de los cuatro fue exige acceso a la API de Render y a alguien
# que sepa leerla. Pasó el 2026-09-04.
#
# Qué pasó, no qué comes: ni la clave, ni un byte de la foto, ni el nombre del
# alimento. Un log es el sitio más fácil de olvidar que existe.
log = logging.getLogger("app.label")


async def get_barcode_lookup():
    """Quien resuelve un EAN contra Open Food Facts.

    Dependencia y no llamada directa por lo mismo que el lector de etiquetas:
    en la suite no hay red, y lo que hay que fijar no es que OFF conteste sino
    qué hacemos con lo que conteste — que es donde está todo el riesgo.
    """
    return fetch


# De la familia que eliges al código que se guarda.
#
# Se pide la **familia** y no el código porque es lo que alguien sabe de un
# brócoli, y porque es el vocabulario que hablan las reglas. Se guarda el primer
# subgrupo de esa familia: `familia()` lo vuelve a leer como la misma familia,
# que es lo único que se consulta. La distinción que se pierde —pescado crudo
# contra cocinado— no la pregunta ninguna regla.
def _codigos_de_familia(nombre: str | None) -> tuple[str | None, str | None]:
    codes = FAMILIAS.get(nombre or "")
    if not codes:
        return None, None
    subgroup = codes[0]
    return subgroup[:2], subgroup


async def get_label_reader():
    """Quien lee la etiqueta, o `None` si la feature está apagada.

    Dependencia y no llamada directa para que la suite pueda ponerle otro
    delante: los tests de esto no llaman a Gemini —no hay red, ni clave, ni
    cuota que gastar en CI— y lo que comprueban es qué hace el backend con lo
    que el modelo conteste, que es donde está todo el riesgo.
    """
    key = settings.gemini_api_key.get_secret_value()
    if not key:
        return None

    async def reader(image: bytes, mime_type: str) -> dict:
        return await read_label(
            image,
            api_key=key,
            model=settings.gemini_model,
            mime_type=mime_type,
            fallback=settings.gemini_fallback_model or None,
        )

    return reader


@router.get("", response_model=list[FoodOut])
async def search_foods(
    q: str = Query(default="", max_length=80),
    user_id: int = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> list[FoodOut]:
    """Foods matching `q`, best match first. Empty `q` lists your own foods —
    which on a fresh account is the only thing there is to show.

    La misma búsqueda que la del chat (`app/food_search.py`): por nombre, marca,
    súper o código de barras, y cada resultado dice cómo casó (`match`).

    Aquí, y no en la búsqueda compartida, tus favoritos van primero (#561): el
    chat no los conoce. Antes del corte, para que uno que casa no se quede fuera
    por ir el treinta y uno; dentro de cada grupo, el orden de siempre."""
    found = await food_search.search(session, user_id, q)
    favorites = await favorite_food_ids(session, user_id)
    if q.strip():
        found.sort(key=lambda hit: hit[0].id not in favorites)
    return [
        to_food_out(f, user_id, favorites).model_copy(update={"match": match})
        for f, match in found[:SEARCH_LIMIT]
    ]


@router.post(
    "",
    response_model=FoodOut,
    status_code=status.HTTP_201_CREATED,
    responses={
        409: {
            "model": BarcodeTakenError,
            "description": "That barcode, or that same product, is already yours",
        }
    },
)
async def create_food(
    payload: FoodIn,
    user_id: int = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> FoodOut:
    """Add a food by hand — the bakery's bread, your mother's piquillos.

    The app's side of the one door into your foods (`add_food`).
    """
    try:
        food = await add_food(session, user_id, payload, source_kind=payload.source_kind)
    except SameProduct as same:
        raise _same_product_exists(same.food) from None
    try:
        await session.commit()
    except IntegrityError:
        # La comprobación de `add_food` resuelve el caso normal; ésta es la carrera
        # que deja pasar, y es la que de verdad ocurre: dos toques seguidos en
        # «Guardar» son dos peticiones que miran antes de que ninguna escriba.
        await session.rollback()
        clash = (
            await session.execute(
                select(Food).where(Food.user_id == user_id, Food.barcode == payload.barcode)
            )
        ).scalar_one_or_none()
        if clash is None:
            raise
        raise _barcode_taken(clash) from None
    await session.refresh(food, ["portions"])
    return to_food_out(food, user_id)


async def add_food(
    session: AsyncSession,
    user_id: int,
    payload: FoodIn,
    *,
    source_note: str | None = None,
    source_kind: str | None = None,
    mcp_operation_id: int | None = None,
    reviewed: bool = False,
    package_source: str | None = None,
) -> Food:
    """La única puerta para tus alimentos: el formulario de la app y un chat.

    Un chat (`mcp_operation_id`) trae cifras que buscó él: el alimento entra
    como `source = 'chat'`, con su fuente. Si las confirmaste en el chat
    (`reviewed`) ya está revisado; si no, queda `needs_review` hasta que lo
    revises en la app. Sin commit: lo hace quien llama.

    Lo que no está pendiente de revisión entra verificado (#412): por ti —el
    formulario, tu «vale» en el chat— o, del chat con la ficha de Open Food
    Facts (`source_kind='off'`), por su código de barras. Y deja su primera
    línea en el historial (`food_changes`).
    """
    refuse_impossible_figures(
        {k: getattr(payload, k) for k in CIFRAS_DE_LA_FUENTE}, payload.nutrient_basis
    )
    if payload.barcode:
        await _refuse_a_taken_barcode(session, user_id, payload.barcode)
    from_chat = mcp_operation_id is not None
    # Los formatos (#413). Sólo `package_grams` es un formato neto en gramos, de
    # la misma fuente que las cifras salvo que quien llama diga otra
    # (`package_source`: el chat da el envase cuando OFF no lo trae en gramos).
    packages = _package_rows(payload.packages) or _package_rows(
        _net_grams(payload.package_grams, package_source or source_kind)
    )
    package_grams = (
        payload.package_grams if payload.package_grams is not None else shopping_grams(packages)
    )
    food = Food(
        user_id=user_id,
        name=payload.name,
        name_folded=fold(payload.name),
        brand=payload.brand or None,
        brand_folded=fold(payload.brand) if payload.brand else None,
        barcode=payload.barcode or None,
        source="chat" if from_chat else "manual",
        # A number you typed off a Spanish label is the European convention,
        # where fibre is counted apart from carbohydrate.
        carb_convention="available",
        kcal_100g=payload.kcal_100g,
        protein_100g=payload.protein_100g,
        fat_100g=payload.fat_100g,
        carbs_100g=payload.carbs_100g,
        fiber_100g=payload.fiber_100g,
        refuse_pct=payload.refuse_pct,
        kcal_basis=payload.kcal_basis,
        package_grams=package_grams,
        nutrient_basis=payload.nutrient_basis,
        package_basis=payload.package_basis,
        packages=packages,
        needs_review=from_chat and not reviewed,
        **identity_columns(payload.manufacturer, payload.retailer, payload.variant, payload.state),
        source_note=source_note,
        source_kind=source_kind,
        mcp_operation_id=mcp_operation_id,
        **dict(
            zip(("group_code", "subgroup_code"), _codigos_de_familia(payload.familia), strict=True)
        ),
    )
    # Otro tuyo con la misma identidad es el mismo producto (#409): ni la app ni
    # el chat lo dan de alta dos veces (la app, desde el 2026-12-08).
    await _refuse_the_same_product(session, user_id, food)
    if not food.needs_review:
        verify(food, "barcode" if from_chat and source_kind == "off" else "user")
    session.add(food)
    await session.flush()
    for portion in _portion_rows(payload.portions, food.id):
        session.add(portion)
    record_change(
        session, food, user_id, "create", snapshot(None), mcp_operation_id=mcp_operation_id
    )
    return food


class SameProduct(Exception):
    """Una corrección dejaría el alimento igual que otro tuyo: mismo nombre,
    marca, variante y estado (docs/identidad-producto.md). La app lo dice con un
    409 y el chat con su mensaje; el alimento que ya lo es va dentro."""

    def __init__(self, food: Food):
        super().__init__(food.name)
        self.food = food


class ImpossibleFigures(HTTPException):
    """Cifras que no caben en 100 g (`nutrition.grams_beyond_100`): un 422."""

    def __init__(self, grams: float):
        super().__init__(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"proteína, grasa, hidratos y fibra suman {grams:g} g: no caben en 100 g",
        )
        self.grams = grams


def refuse_impossible_figures(figures: dict, basis: str | None, convention="available") -> None:
    """La comprobación de coherencia que nadie puede saltarse, ni la app ni un
    chat: las partes de 100 g no pesan más de 100 g. Las kcal que no cuadran
    con los macros son otra cosa —una sospecha— y la decide quien llama."""
    beyond = grams_beyond_100(
        figures.get("protein_100g"),
        figures.get("fat_100g"),
        figures.get("carbs_100g"),
        figures.get("fiber_100g"),
        carb_convention=convention,
        basis=basis,
    )
    if beyond is not None:
        raise ImpossibleFigures(beyond)


def identity_columns(manufacturer, retailer, variant, state) -> dict:
    """Las columnas de identidad (docs/identidad-producto.md) de un alta."""
    return {
        "manufacturer": manufacturer or None,
        "retailer": retailer or None,
        "retailer_folded": fold(retailer) if retailer else None,
        "variant": variant or None,
        "state": state or None,
    }


async def _refuse_a_taken_barcode(
    session: AsyncSession, user_id: int, barcode: str, *, except_food_id: int | None = None
) -> None:
    """Salta con un 409 si ese código ya es de otro alimento tuyo.

    El mismo código escrito con otro relleno («08480000123456») es el mismo
    código (`gtin_forms`): darlo de alta otra vez sería un duplicado.

    `except_food_id` deja que una corrección reescriba el código que el
    alimento ya tenía sin chocar consigo mismo (mismo motivo por el que el
    renombrado de ejercicios se excluye de su propia comprobación).
    """
    forms = gtin_forms(barcode) or (barcode,)
    stmt = select(Food).where(Food.user_id == user_id, Food.barcode.in_(forms))
    if except_food_id is not None:
        stmt = stmt.where(Food.id != except_food_id)
    clash = (await session.execute(stmt.order_by(Food.id))).scalars().first()
    if clash is not None:
        raise _barcode_taken(clash)


def _same_product_exists(existing: Food) -> HTTPException:
    """El 409 de dar de alta otra vez un producto que ya tienes, con cuál es."""
    brand = f" ({existing.brand})" if existing.brand else ""
    return HTTPException(
        status_code=status.HTTP_409_CONFLICT,
        detail=BarcodeTaken(
            message=f"ya tienes ese producto: «{existing.name}»{brand}, alimento {existing.id}. "
            "Mismo nombre, marca, variante y estado",
            food=BarcodeClash(id=existing.id, name=existing.name, brand=existing.brand),
        ).model_dump(),
    )


def _barcode_taken(clash: Food) -> HTTPException:
    """El 409 de un código repetido, con el alimento que ya lo lleva dentro.

    Mismo trato que el 409 del renombrado: el número por sí solo no deja hacer
    nada. La búsqueda va por nombre y no por código, así que el cliente no
    tiene forma de encontrar el alimento que choca — y es casi siempre uno que
    acabas de crear sin enterarte.
    """
    return HTTPException(
        status_code=status.HTTP_409_CONFLICT,
        detail=BarcodeTaken(
            message="ya tienes un alimento con ese código de barras",
            food=BarcodeClash(id=clash.id, name=clash.name, brand=clash.brand),
        ).model_dump(),
    )


def _net_grams(grams: float | None, source: str | None) -> list[PackageIn]:
    """El envase de siempre (`package_grams`) como formato: neto, en gramos."""
    if grams is None:
        return []
    return [
        PackageIn(net_quantity=grams, net_unit="g", source=source if source in SOURCES else None)
    ]


def _package_rows(packages: list[PackageIn]) -> list[FoodPackage]:
    """Los formatos tal como se guardan. Compartido por el alta y la corrección."""
    return [FoodPackage(**p.model_dump()) for p in packages]


def shopping_grams(packages: list[FoodPackage]) -> float | None:
    """El envase que cuenta la lista de la compra: el primer formato en gramos.
    Un volumen no es masa, y sin ninguno se compra al peso."""
    return next((p.net_quantity for p in packages if p.net_unit == "g" and p.net_quantity), None)


def _portion_rows(portions, food_id: int) -> list[Portion]:
    """Las raciones tal y como se guardan, con una sola por defecto.

    La primera **marcada** gana, no la primera a secas: un valor por defecto
    ambiguo no es un valor por defecto, pero exigir que sea la de arriba
    descartaba en silencio la marca de cualquier otra y dejaba el alimento sin
    ninguna. Compartida entre el alta y la corrección para que la regla no se
    conteste distinto según por dónde entres.
    """
    default_at = next((i for i, p in enumerate(portions) if p.is_default), None)
    return [
        Portion(food_id=food_id, label=p.label, grams=p.grams, is_default=i == default_at)
        for i, p in enumerate(portions)
    ]


async def known_barcode(session: AsyncSession, user_id: int, code: str) -> Food | None:
    """El alimento que ya lleva ese código: el tuyo antes que el del catálogo.

    Lo tuyo va antes porque es lo que corregiste. Después, el catálogo
    compartido: los productos del súper que importa `scripts/import_off.py` ya
    están en la base, y escanear uno es lo mismo que escanear uno tuyo. Lo
    comparten el escáner de la app y el chat (`find_barcode`), para que un
    mismo código no conteste distinto según por dónde entres.

    Inequívoco (#409): el código se busca en todas sus formas (`gtin_forms`:
    con y sin el 0 de relleno), y si el catálogo lo tuviera dos veces gana
    siempre la misma fila —la más completa, y a igualdad la más antigua—, no la
    que la base devuelva primero.
    """
    forms = gtin_forms(code) or (code,)
    for owner in (Food.user_id == user_id, Food.user_id.is_(None)):
        found = list(
            (
                await session.execute(
                    select(Food)
                    .options(selectinload(Food.portions))
                    .where(Food.barcode.in_(forms), owner, Food.archived.is_(False))
                    .order_by(Food.id)
                )
            ).scalars()
        )
        if found:
            return max(found, key=lambda f: (_completitud(f), -f.id))
    return None


@router.get("/barcode/{ean}", response_model=BarcodeLookupOut)
async def scan_barcode(
    ean: str,
    lookup=Depends(get_barcode_lookup),
    user_id: int = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> BarcodeLookupOut:
    """Resuelve un código de barras. La puerta barata.

    Primero mira si ya lo tienes: **un producto conocido no consulta a nadie**,
    así que la segunda vez que escaneas el mismo yogur funciona sin red, sin
    espera y sin gastar la cuota de fotos. Ésa es la regla que hace que esto
    valga la pena, y la que el escáner suele romper.

    Si no lo tienes, se lo pregunta a Open Food Facts y devuelve una
    **propuesta** para el formulario. No escribe: dar de alta sigue siendo cosa
    de alguien mirando lo que hay escrito. Que un código acierte no es permiso.

    Ninguna de sus salidas es un callejón — la peor te deja tecleando con el
    código ya puesto, que es una línea menos que antes de escanear.
    """
    started = perf_counter()

    def note(outcome: str, **fields) -> None:
        parts = " ".join(f"{k}={v}" for k, v in fields.items() if v not in (None, "", ()))
        log.info(
            "barcode scan: outcome=%s ms=%d %s",
            outcome,
            round((perf_counter() - started) * 1000),
            parts,
        )

    code = ean.strip()
    if not looks_like_a_barcode(code):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="eso no es un código de barras",
        )

    known = await known_barcode(session, user_id, code)
    if known is not None:
        # `asked=no` es la línea que dice que la regla se está cumpliendo: un
        # producto conocido no sale a la red. Si esto empieza a salir `yes` para
        # cosas que ya tienes, el escáner ha dejado de ser la puerta barata.
        resolution = "mine" if known.user_id == user_id else "catalogue"
        note(resolution, asked="no")
        favorites = await favorite_food_ids(session, user_id)
        return BarcodeLookupOut(
            barcode=code, food=to_food_out(known, user_id, favorites), resolution=resolution
        )

    try:
        payload = await lookup(code)
        read = read_product(code, payload)
    except NotFound:
        note("unknown", asked="yes")
        return BarcodeLookupOut(barcode=code, refusal="unknown", resolution="unknown")
    except Unusable as refused:
        # Con su motivo: «no me vale» sin decir por qué se lee como un fallo de
        # la app, y esto no lo es — es una ficha que no da para lo que pide la
        # base de datos.
        note("unusable", asked="yes", reason=repr(refused.reason))
        return BarcodeLookupOut(
            barcode=code,
            refusal="unusable",
            refused_reason=refused.reason,
            resolution="unusable",
        )
    except Unreachable as exc:
        note("offline", asked="yes", error=type(exc.__cause__).__name__)
        return BarcodeLookupOut(barcode=code, refusal="offline", resolution="offline")

    off_by = kcal_disagreement(**read.nutrients)
    note(
        "off",
        asked="yes",
        per=read.per,
        read=sum(1 for v in read.nutrients.values() if v is not None),
        mismatch=f"{off_by[0]}vs{off_by[1]}" if off_by else None,
    )
    return BarcodeLookupOut(
        barcode=code,
        name=read.name,
        brand=read.brand,
        per=read.per,
        nutrients=read.nutrients,
        mismatch=KcalMismatch(declared=off_by[0], computed=off_by[1]) if off_by else None,
        resolution="open_food_facts",
        provenance=provenance_out(proposal(code, read.per)),
    )


@router.post("/label", response_model=LabelReadOut, dependencies=[Depends(spend_llm_call)])
async def read_a_label(
    photo: UploadFile = File(...),
    reader=Depends(get_label_reader),
    user_id: int = Depends(get_current_user),
) -> LabelReadOut:
    """Lee la tabla nutricional de una foto y **propone** un alta.

    No escribe. Devuelve lo que rellenaría el formulario, y el formulario sigue
    siendo la única puerta del catálogo — la misma regla que ya vale para el
    import y para el parser. Que la foto acierte no la convierte en permiso.

    Las tres salidas acaban en el mismo sitio, el formulario, y sólo cambia con
    cuánto viene puesto:

    - se leyó          → campos rellenos, y en pantalla de qué columna salieron
    - `refusal=column` → en blanco, porque lo leído era por ración o por 100 ml
    - `refusal=unreadable` → en blanco, porque no hubo respuesta

    Ninguna es un callejón: un fallo aquí te deja tecleando, que es exactamente
    donde estabas antes de que existiera el botón.
    """
    started = perf_counter()

    def note(outcome: str, **fields) -> None:
        parts = " ".join(f"{k}={v}" for k, v in fields.items() if v not in (None, "", ()))
        elapsed = round((perf_counter() - started) * 1000)
        log.info("label read: outcome=%s ms=%d %s", outcome, elapsed, parts)

    if reader is None:
        note("not_configured")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="la lectura de etiquetas no está configurada",
        )
    image = await photo.read()
    if len(image) > MAX_PHOTO_BYTES:
        note("too_big", kb=len(image) // 1024)
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="la foto es demasiado grande",
        )
    try:
        payload = await reader(image, photo.content_type or "image/jpeg")
    except LabelUnreadable as exc:
        # Sin red, saturado, respuesta rara: da igual cuál, se termina tecleando.
        # La cuota es la excepción y viaja aparte, porque repetir la foto no la
        # arregla y hay que decirlo o te quedas insistiendo.
        if exc.quota:
            note("quota", model=settings.gemini_model, scope=exc.quota)
            return LabelReadOut(
                refusal="quota",
                quota_scope=exc.quota,
                nutrients=dict(UNKNOWN_NUTRIENTS),
            )
        # Lo que contestó la API —`503`, `ReadTimeout`—, no su mensaje: no puede
        # llevar dentro trozos de la petición. Sin `detail`, la clase del error
        # de debajo; con ella sola, hasta el 2026-10-05 el log decía
        # `ModelUnavailable` a todo, que es el nombre del envoltorio.
        note(
            "unreadable",
            model=settings.gemini_model,
            error=exc.detail or type(exc.__cause__).__name__,
        )
        return LabelReadOut(refusal="unreadable", nutrients=dict(UNKNOWN_NUTRIENTS))
    try:
        read = read_from_payload(payload)
    except ColumnRefused as refused:
        note("column", model=settings.gemini_model, header=repr(refused.header))
        # Rechazada entera, no reescalada. El nombre y la marca tampoco se
        # aprovechan: si la columna estaba mal leída, lo demás de esa lectura no
        # merece más confianza que ella.
        return LabelReadOut(
            refusal="column",
            refused_column=refused.header,
            nutrients=dict(UNKNOWN_NUTRIENTS),
        )
    # Lo único que caza un dígito mal leído: las kcal y los macros de una
    # etiqueta tienen que dar lo mismo, y un 3 leído como 8 rompe la igualdad.
    off_by = kcal_disagreement(**read.nutrients)
    note(
        "ok",
        model=settings.gemini_model,
        per=read.per,
        mismatch=f"{off_by[0]}vs{off_by[1]}" if off_by else None,
        # Cuántas cifras se creyeron y cuántas se tiraron. Es lo que dice, con
        # el tiempo, si el modelo va bien — sin guardar ni una etiqueta.
        read=sum(1 for v in read.nutrients.values() if v is not None),
        dropped=",".join(read.dropped),
    )
    return LabelReadOut(
        name=read.name,
        brand=read.brand,
        column_header=read.column_header,
        per=read.per,
        # La transcripción viaja a la pantalla. Es lo único que contesta a «¿qué
        # ha leído?» sin obligar a creerse el veredicto — y sin ella, un
        # formulario vacío y uno relleno se explican igual de mal.
        rows=[str(row) for row in (payload.get("rows") or [])][:20],
        nutrients=read.nutrients,
        dropped=list(read.dropped),
        mismatch=KcalMismatch(declared=off_by[0], computed=off_by[1]) if off_by else None,
    )


# El repertorio: cuántas entradas se miran para construirlo, y desde cuándo.
#
# Comer es repetirse, pero lo que repites cambia: un mes de arroz no puede
# seguir mandando en marzo. La ventana es lo que hace que la rejilla se parezca
# a lo que comes *ahora*, y el tope es lo que impide que un diario de dos años
# se traiga entero para contar cuatro filas.
FREQUENT_WINDOW_DAYS = 90
FREQUENT_SCAN = 400


@router.get("/frequent", response_model=list[FrequentFoodOut])
async def frequent_foods(
    limit: int = Query(default=6, ge=1, le=12),
    # Comida simple, «Otra cosa»: lo que sueles comer *en esa comida*. Con
    # ella, el recuento y la cantidad salen sólo de lo apuntado ahí: la leche
    # de la cena no es la del desayuno.
    slot: Literal["desayuno", "comida", "cena", "snack"] | None = Query(default=None),
    user_id: int = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> list[FrequentFoodOut]:
    """Lo que sueles comer, lo más repetido primero.

    Va **antes** de `/{food_id}` a propósito: declarado después, «frequent» se
    leería como un id y la ruta contestaría 422 sin llegar aquí.

    El recuento se hace en Python y no en SQL. Son cuatrocientas filas como
    mucho, y la moda de los gramos —la cantidad que de verdad repites, no la
    última que escribiste— pide una ventana que SQLite y Postgres no escriben
    igual. Con este volumen, la claridad gana.
    """
    since = date.today() - timedelta(days=FREQUENT_WINDOW_DAYS)
    entries = list(
        (
            await session.execute(
                select(LogEntry)
                .where(
                    LogEntry.user_id == user_id,
                    LogEntry.log_date >= since,
                    *([LogEntry.meal_slot == slot] if slot else []),
                )
                .order_by(LogEntry.logged_at.desc(), LogEntry.id.desc())
                .limit(FREQUENT_SCAN)
            )
        )
        .scalars()
        .all()
    )

    # `food_id` es nulo cuando el alimento se borró del catálogo: la fila del
    # diario sigue leyéndose por su nombre congelado, pero no hay nada que
    # volver a registrar de un toque, así que no entra en el repertorio.
    tally: dict[int, list[LogEntry]] = {}
    for entry in entries:
        if entry.food_id is not None:
            tally.setdefault(entry.food_id, []).append(entry)

    # Lo más repetido primero; a igualdad, lo más reciente. `entries` ya viene
    # de la más nueva a la más vieja, así que la primera de cada grupo lo dice.
    ranked = sorted(tally.items(), key=lambda kv: (-len(kv[1]), -kv[1][0].id))[:limit]
    if not ranked:
        return []

    foods = {
        food.id: food
        for food in (
            await session.execute(
                # Sin `defer(nutrients_json)`, a diferencia de la búsqueda:
                # `calcular_nutrientes` lo lee, y una columna diferida se
                # cargaría sola con IO síncrona dentro del bucle asíncrono.
                select(Food).where(
                    Food.id.in_([food_id for food_id, _ in ranked]),
                    # `visible_foods` y no un `or_` a mano: además de lo que
                    # es tuyo y lo que es de todos, deja fuera lo archivado — un
                    # alimento que retiraste no puede volver de un toque.
                    visible_foods(user_id),
                )
            )
        )
        .unique()
        .scalars()
        .all()
    }

    favorites = await favorite_food_ids(session, user_id)
    out: list[FrequentFoodOut] = []
    for food_id, rows in ranked:
        food = foods.get(food_id)
        if food is None:
            continue
        item = _del_repertorio(food, rows)
        item.favorite = food_id in favorites
        out.append(item)
    return out


# Cuántas entradas se miran para saber qué alimentos son tuyos y con qué cantidad.
MINE_SCAN = 5000


@router.get("/mine", response_model=list[FrequentFoodOut])
async def my_foods(
    user_id: int = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> list[FrequentFoodOut]:
    """Tus alimentos (#559): los que has apuntado alguna vez, lo más repetido
    primero, y detrás los que diste de alta y no has apuntado. Del catálogo
    compartido, sólo lo que apuntaste o marcaste: aquí se elige entre lo que
    comes, no se busca algo nuevo.

    Tus favoritos (#561) van delante de todo lo demás, entre ellos en ese mismo
    orden.

    Va **antes** de `/{food_id}`, como `/frequent`. Los que nunca has apuntado
    vienen con 100 g y `times` a 0: no hay cantidad tuya que proponer.
    """
    tally: dict[int, list[LogEntry]] = {}
    for entry in await session.scalars(
        select(LogEntry)
        .where(LogEntry.user_id == user_id, LogEntry.food_id.is_not(None))
        .order_by(LogEntry.logged_at.desc(), LogEntry.id.desc())
        .limit(MINE_SCAN)
    ):
        tally.setdefault(entry.food_id, []).append(entry)
    favorites = await favorite_food_ids(session, user_id)
    foods = {
        food.id: food
        for food in await session.scalars(
            select(Food).where(
                visible_foods(user_id),
                or_(Food.id.in_({*tally, *favorites}), Food.user_id == user_id),
            )
        )
    }
    tomas = await leer_tomas(session, foods)
    ranked = sorted(tally.items(), key=lambda kv: (-len(kv[1]), -kv[1][0].id))
    out = [_del_repertorio(foods[food_id], rows) for food_id, rows in ranked if food_id in foods]
    nuevos = sorted((f for f in foods.values() if f.id not in tally), key=lambda f: f.name_folded)
    out += [
        FrequentFoodOut(
            food_id=f.id, name=f.name, brand=f.brand, grams=100, kcal=macros_de(f, 100)["kcal"], times=0
        )
        for f in nuevos
    ]
    for item in out:
        item.short_name, item.familia = tomas[item.food_id]
        item.favorite = item.food_id in favorites
    return sorted(out, key=lambda item: not item.favorite)


def _del_repertorio(
    food: Food, rows: list[LogEntry], meal_slot: str | None = None, times: int | None = None
) -> FrequentFoodOut:
    """Un alimento del repertorio desde sus entradas, de la más nueva a la más vieja."""
    # La cantidad que más repites, con su medida si fue una: «2 cdas» se
    # repite como «2 cdas», no como los 30 g que pesan.
    measure, measure_count, grams = _most_repeated(
        (row.measure, row.measure_count, row.grams) for row in rows
    )
    # Como se pesó la última vez: con hueso o sin él.
    with_bone = rows[0].edible_grams is not None
    try:
        kcal = nutrientes_de_lo_pesado(food, grams, with_bone)[0]["kcal"]
    except ValueError:
        # Nadie sabe ya si sus kcal cuentan el hueso: sin previsión.
        kcal = None
    return FrequentFoodOut(
        food_id=food.id,
        name=food.name,
        brand=food.brand,
        grams=grams,
        kcal=kcal,
        meal_slot=meal_slot or _most_repeated(row.meal_slot for row in rows),
        times=times if times is not None else len(rows),
        with_bone=with_bone,
        measure=measure,
        measure_count=measure_count,
    )


# Lo de siempre de cada comida (diseño nuevo, #474): lo que tomas en ella en al
# menos el 40 % de los días que la apuntas, y como mínimo tres días. Sin suelo,
# una semana con dos desayunos convertiría en costumbre cualquier cosa; sin la
# proporción, lo que tomaste tres veces en tres meses saldría cada mañana.
HABITUAL_MIN_DAYS = 3
HABITUAL_MIN_SHARE = 0.4
HABITUAL_SCAN = 1500


@router.get("/habitual", response_model=list[FrequentFoodOut])
async def habitual_foods(
    user_id: int = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> list[FrequentFoodOut]:
    """Lo de siempre de cada comida, con la cantidad que repites en ella.

    Va **antes** de `/{food_id}`, como `/frequent`. `times` son los días, no las
    entradas: dos cucharadas en el mismo desayuno no son dos desayunos.
    """
    since = date.today() - timedelta(days=FREQUENT_WINDOW_DAYS)
    entries = (
        await session.scalars(
            select(LogEntry)
            .where(
                LogEntry.user_id == user_id,
                LogEntry.log_date >= since,
                LogEntry.meal_slot.is_not(None),
            )
            .order_by(LogEntry.logged_at.desc(), LogEntry.id.desc())
            .limit(HABITUAL_SCAN)
        )
    ).all()

    dias_de: dict[str, set[date]] = {}
    filas: dict[tuple[str, int], list[LogEntry]] = {}
    for entry in entries:
        dias_de.setdefault(entry.meal_slot, set()).add(entry.log_date)
        # Lo de dentro de un plato no es costumbre por su cuenta: «Tomate frito»
        # suelto no es lo que cenas cuando cenas fajitas (#528).
        if entry.food_id is not None and entry.group_id is None and entry.dish_id is None:
            filas.setdefault((entry.meal_slot, entry.food_id), []).append(entry)

    habituales = []
    for (slot, food_id), rows in filas.items():
        dias = len({row.log_date for row in rows})
        if dias >= HABITUAL_MIN_DAYS and dias / len(dias_de[slot]) >= HABITUAL_MIN_SHARE:
            habituales.append((slot, food_id, rows, dias))
    if not habituales:
        return []

    foods = {
        food.id: food
        for food in (
            await session.execute(
                select(Food).where(
                    Food.id.in_({food_id for _, food_id, _, _ in habituales}),
                    visible_foods(user_id),
                )
            )
        )
        .unique()
        .scalars()
        .all()
    }
    orden = {slot: i for i, slot in enumerate(get_args(MealSlot))}
    habituales.sort(key=lambda h: (orden.get(h[0], 99), -h[3], -h[2][0].id))
    tomas = await leer_tomas(session, foods)
    favorites = await favorite_food_ids(session, user_id)
    out = []
    for slot, food_id, rows, dias in habituales:
        if food_id not in foods:
            continue
        item = _del_repertorio(foods[food_id], rows, meal_slot=slot, times=dias)
        item.short_name, item.familia = tomas[food_id]
        item.favorite = food_id in favorites
        out.append(item)
    return out


USUAL_AMOUNTS = 3


@router.get("/bone-reference", response_model=BoneReferenceOut)
async def bone_reference(
    name: str = Query(min_length=1, max_length=160),
    _user_id: int = Depends(get_current_user),
) -> BoneReferenceOut:
    """El hueso típico de un nombre, para que el alta proponga «Lleva hueso».

    Sólo lee la tabla de `refuse.py`; no toca la base. Antes de `/{food_id}`,
    que si no se quedaría con «bone-reference» como si fuera un id.
    """
    ref = referencia(name)
    return BoneReferenceOut(refuse_pct=ref.refuse_pct if ref else None)


@router.get("/{food_id}/usual", response_model=list[UsualAmountOut])
async def usual_amounts(
    food_id: int,
    user_id: int = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> list[UsualAmountOut]:
    """Las cantidades que repites para este alimento, la más repetida primero.

    La misma ventana y el mismo desempate que `/frequent`, para que la rejilla y
    la hoja hablen de lo mismo. Sin índice nuevo ni nada precalculado: son las
    entradas de un alimento en noventa días, y cualquier dato derivado habría que
    mantenerlo al día en cada escritura — y `recompute` reescribe entradas.

    Se agrupa en Python y no con `GROUP BY round(grams, 1)`: Postgres no tiene
    `round` para `double precision` con decimales, y SQLite sí, así que la
    consulta que pasaría los tests reventaría en producción.
    """
    await _load(session, food_id, user_id)
    since = date.today() - timedelta(days=FREQUENT_WINDOW_DAYS)
    rows = (
        await session.execute(
            select(LogEntry.grams, LogEntry.measure, LogEntry.measure_count)
            .where(
                LogEntry.user_id == user_id,
                LogEntry.food_id == food_id,
                LogEntry.log_date >= since,
            )
            .order_by(LogEntry.logged_at.desc(), LogEntry.id.desc())
        )
    ).all()

    # Redondeado a la décima: 125 y 125,00001 son la misma cantidad, y la
    # aritmética de una ración por cuántas deja colas así. Una medida casera
    # cuenta por sí misma: «2 cdas» y «30 g» son dos cantidades distintas.
    counts: dict[tuple, int] = {}
    grams_of: dict[tuple, float] = {}
    for grams, measure, measure_count in rows:
        key = (measure, measure_count) if measure else (None, round(grams, 1))
        counts[key] = counts.get(key, 0) + 1
        grams_of.setdefault(key, round(grams, 1))
    if not counts:
        return []
    # `sorted` es estable y `counts` guarda el orden de la primera aparición,
    # que es la más reciente: a igualdad, gana lo último que hiciste.
    ranked = [key for key, _ in sorted(counts.items(), key=lambda kv: -kv[1])[:USUAL_AMOUNTS]]
    # La última siempre entra, porque con su unidad se abre la hoja. Si no
    # llegó a las tres primeras, ocupa el sitio de la tercera: tiene como
    # mucho sus mismas veces, así que el orden no cambia.
    latest = next(iter(counts))
    if latest not in ranked:
        ranked[-1] = latest
    return [
        UsualAmountOut(
            grams=grams_of[key],
            times=counts[key],
            measure=key[0],
            measure_count=key[1] if key[0] else None,
            latest=key == latest,
        )
        for key in ranked
    ]


@router.post("/{food_id}/portions", response_model=PortionOut, status_code=status.HTTP_201_CREATED)
async def add_my_portion(
    food_id: int,
    payload: MyPortionIn,
    user_id: int = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> PortionOut:
    """Una ración tuya sobre cualquier alimento que veas, también del catálogo.

    No es editar el alimento —el catálogo compartido no se toca—: es tu dato sobre
    él, que sólo ves tú. Lo escribe el modal de la voz cuando confirmas cuánto
    pesa «un huevo» (docs/registro-por-voz.md). Si ya tenías una con esa
    etiqueta —sin mirar mayúsculas ni tildes—, se corrige en vez de duplicarse.
    Es la corrección explícita de una medida (`app/my_measures.py`, la misma
    que usa el chat): lo ya apuntado no cambia.
    """
    food = await _load(session, food_id, user_id)
    change = set_user_portion(session, food, user_id, payload.label, payload.grams)
    await session.commit()
    return PortionOut.model_validate(change.portion)


@router.delete("/{food_id}/portions/{portion_id}", status_code=status.HTTP_204_NO_CONTENT)
async def forget_my_portion(
    food_id: int,
    portion_id: int,
    user_id: int = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> None:
    """Olvida una ración tuya. Sólo las tuyas: las del alimento se corrigen con
    el alimento y las de otra persona no existen para ti (404 las dos).

    Sin ella vuelve a valer la del alimento, si la tiene; si no, la próxima vez
    se pregunta el peso. Las entradas que se apuntaron con ella conservan sus
    gramos: `log_entries` congela y no apunta a `portions`.
    """
    food = await _load(session, food_id, user_id)
    mine = next((p for p in food.portions if p.id == portion_id and p.user_id == user_id), None)
    if mine is None:
        raise HTTPException(status_code=404, detail="portion not found among yours")
    reset_user_portion(session, food, user_id, mine.label)
    await session.commit()


@router.get("/{food_id}", response_model=FoodOut)
async def get_food(
    food_id: int,
    user_id: int = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> FoodOut:
    food = await _load(session, food_id, user_id)
    return to_food_out(food, user_id, await favorite_food_ids(session, user_id))


@router.put("/{food_id}/favorite", status_code=status.HTTP_204_NO_CONTENT)
async def mark_favorite(
    food_id: int,
    user_id: int = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> None:
    """Marca un alimento que ves como favorito tuyo (#561), también uno del
    catálogo compartido: no escribe en el alimento. Repetirlo no cambia nada."""
    food = await _load(session, food_id, user_id)
    await mark_food(session, user_id, food.id)


@router.delete("/{food_id}/favorite", status_code=status.HTTP_204_NO_CONTENT)
async def unmark_favorite(
    food_id: int,
    user_id: int = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> None:
    """Quita la marca. Si no la tenía, ya está como se pide."""
    food = await _load(session, food_id, user_id)
    await unmark_food(session, user_id, food.id)


@router.get("/{food_id}/changes", response_model=list[FoodChangeOut])
async def food_changes(
    food_id: int,
    user_id: int = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> list[FoodChangeOut]:
    """El historial de un alimento tuyo, del más antiguo al último (#412).

    Lo de otro no existe (404), como al leerlo. El catálogo compartido no tiene
    historial que enseñar: lo escriben los imports, no esta app.
    """
    food = await _load(session, food_id, user_id)
    if food.user_id != user_id:
        return []
    rows = await session.scalars(
        select(FoodChange)
        .where(FoodChange.food_id == food.id, FoodChange.user_id == user_id)
        .order_by(FoodChange.id)
    )
    return [
        FoodChangeOut(
            at=row.created_at if row.created_at.tzinfo else row.created_at.replace(tzinfo=UTC),
            action=row.action,
            channel=row.channel,
            changes=json.loads(row.changes),
            source_note=row.source_note,
            source_kind=row.source_kind,
            redone_entries=row.redone_entries,
        )
        for row in rows
    ]


@router.patch(
    "/{food_id}",
    response_model=FoodOut,
    responses={409: {"model": BarcodeTakenError, "description": "That barcode is already yours"}},
)
async def correct_food(
    food_id: int,
    payload: FoodPatch,
    user_id: int = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> FoodOut:
    """Correct a food you created.

    Nothing already in the diary moves. `log_entries` froze its numbers when the
    entry was written, and this endpoint does not go looking for them — a label
    you misread in March must not silently restate what February's totals were.

    The one exception is a provisional food (a chat created it, nobody reviewed
    it): its figures were never true on any day, so correcting it redoes every
    entry logged with it, and says how many in `recomputed`.
    """
    food = await _load(session, food_id, user_id)
    if food.user_id != user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="the shared catalogue is not editable",
        )
    try:
        recomputed = await fix_food(session, user_id, food, payload)
    except SameProduct as same:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=BarcodeTaken(
                message="ya tienes ese producto: mismo nombre, marca, variante y estado",
                food=BarcodeClash(id=same.food.id, name=same.food.name, brand=same.food.brand),
            ).model_dump(),
        ) from None
    await session.commit()
    await session.refresh(food, ["portions"])
    favorites = await favorite_food_ids(session, user_id)
    return to_food_out(food, user_id, favorites).model_copy(update={"recomputed": recomputed})


def _replace_lists(food: Food, fields: dict, payload: FoodPatch) -> None:
    """Raciones y formatos: la lista entera sustituye a la anterior. Se puede
    rehacer sin miedo porque el diario guarda los gramos ya resueltos y nunca
    un puntero a una ración ni a un formato: nada de lo apuntado se mueve."""
    if "portions" in fields:
        fields.pop("portions")
        food.portions.clear()
        food.portions.extend(_portion_rows(payload.portions or [], food.id))
    if "packages" in fields:
        fields.pop("packages")
        food.packages.clear()
        food.packages.extend(_package_rows(payload.packages or []))
        food.package_grams = shopping_grams(food.packages)


class BadPackages(ValueError):
    """Un cambio de formatos que no se puede aplicar sin suponer (#417): un `id`
    que no es de este alimento, dos formatos a los que podría referirse, o un
    formato que, como quedaría, no cuadra. El mensaje va para el chat."""


# Los campos de un alimento que son sólo cómo se vende. Corregir sólo esto no
# toca cifras: ni lo revisa ni rehace nada (#417).
FORMAT_FIELDS = frozenset({"packages", "package_basis"})


def _package_dict(row: FoodPackage) -> dict:
    return {k: getattr(row, k) for k in PackageIn.model_fields}


def _valid_package(values: dict) -> PackageIn:
    try:
        return PackageIn(**values)
    except ValueError as exc:
        errors = getattr(exc, "errors", None)
        message = errors()[0]["msg"] if errors else str(exc)
        raise BadPackages(f"that package does not add up ({message}): check the label") from None


def _target(rows: list[FoodPackage], change) -> FoodPackage | None:
    """El formato que ya tiene el alimento al que se refiere un cambio sin `id`:
    el del mismo neto (y, si hay varios, el de la misma etiqueta). Varios que
    podrían serlo no se eligen: se pregunta."""
    if change.net_quantity is None:
        return None
    same = [
        r
        for r in rows
        if r.net_quantity == change.net_quantity and r.net_unit == (change.net_unit or r.net_unit)
    ]
    if len(same) > 1 and change.label:
        same = [r for r in same if r.label and fold(r.label) == fold(change.label)] or same
    if len(same) > 1:
        ids = ", ".join(str(r.id) for r in same)
        raise BadPackages(
            f"the food has several formats of {change.net_quantity:g} {change.net_unit or 'g'} "
            f"(ids {ids}): say which one with its id"
        )
    return same[0] if same else None


def _check_edit(edit: PackageEdit, by_id: dict) -> None:
    """Lo que no se puede aplicar sin suponer: ids ajenos, repetidos o que se
    cambian y se quitan a la vez, y un `replace` a medias."""
    named = [c.id for c in edit.changes if c.id is not None]
    if edit.replace and (not edit.changes or named or edit.remove):
        raise BadPackages(
            "replace_packages needs the whole new list of packages, without ids and "
            "without remove_package_ids"
        )
    unknown = [i for i in [*named, *edit.remove] if i not in by_id]
    if unknown:
        raise BadPackages(
            f"package id {unknown[0]} is not a format of this food: take the ids from search_foods"
        )
    if len(set(named)) != len(named) or set(named) & set(edit.remove):
        raise BadPackages("each package id can be changed once, or removed, not both")


def _starting_rows(food: Food, edit: PackageEdit) -> list[FoodPackage]:
    """Los formatos sobre los que se aplican los cambios: ninguno si se
    sustituyen; si no, los que hay menos los que se quitan, con el envase de
    antes de #413 convertido en uno más para no perderlo por omisión."""
    if edit.replace:
        food.packages.clear()
        return []
    rows = list(food.packages)
    if not rows and food.package_grams is not None and (edit.changes or edit.remove):
        legacy = FoodPackage(net_quantity=food.package_grams, net_unit="g")
        food.packages.append(legacy)
        rows = [legacy]
    for row in [r for r in rows if r.id in edit.remove]:
        food.packages.remove(row)
        rows.remove(row)
    return rows


def edit_packages(food: Food, edit: PackageEdit, basis: str | None) -> None:
    """Aplica `edit` a los formatos de `food` sin rehacer los demás (#417).

    Los que no se nombran se quedan con su `id`; un formato sólo desaparece si
    se quita por su `id` o si `replace` dice que la lista es la nueva. El envase
    de antes de #413 (`package_grams` sin filas) se conserva como un formato más
    antes de tocar nada, para que añadir uno no lo borre por omisión. `basis` es
    la base como quedaría: por escurrido pide algún peso escurrido."""
    by_id = {r.id: r for r in food.packages}
    _check_edit(edit, by_id)
    rows = _starting_rows(food, edit)
    for change in edit.changes:
        row = by_id[change.id] if change.id is not None else _target(rows, change)
        given = change.model_dump(exclude_unset=True, exclude={"id"})
        if row is None:
            new = FoodPackage(**_valid_package(given).model_dump())
            food.packages.append(new)
            rows.append(new)
            continue
        merged = _valid_package(_package_dict(row) | given)
        for key, value in merged.model_dump().items():
            setattr(row, key, value)

    if basis == "drained" and not any(r.drained_grams for r in food.packages):
        raise BadPackages(
            "figures per drained product need the drained weight of a package: "
            "give drained_grams from the label"
        )
    food.package_grams = shopping_grams(food.packages)


async def fix_food(
    session: AsyncSession,
    user_id: int,
    food: Food,
    payload: FoodPatch,
    *,
    source_note: str | None = None,
    source_kind: str | None = None,
    mcp_operation_id: int | None = None,
    package_edit: PackageEdit | None = None,
) -> int | None:
    """La única forma de corregir un alimento tuyo: «Corregir» en la app y un chat.

    Como `add_food` para dar de alta: `PATCH /foods/{id}` y la herramienta
    `correct_food` del MCP pasan por aquí, así que las reglas son las mismas.
    `food` ya es tuyo —el catálogo lo rechaza quien llama, cada uno con su
    mensaje—. Un chat que trae cifras nuevas trae también su fuente
    (`source_note`, `source_kind`), que sustituye a la anterior.

    Devuelve cuántas entradas se rehicieron (sólo de un provisional) o `None`
    si el diario se queda congelado. Sin commit: lo hace quien llama.

    Desde #412, además: las cifras como quedarían tienen que caber en 100 g
    (422); un cambio de nombre, marca, variante o estado no puede dejarlo igual
    que otro alimento tuyo (`SameProduct`); corregirlo lo verifica (por ti); y
    deja una línea en el historial con lo que cambió, por dónde y con qué
    fuente (`mcp_operation_id` dice qué chat).
    """
    before = snapshot(food)
    fields = payload.model_dump(exclude_unset=True)
    # Sólo cómo se vende (#417): ni cifras ni identidad. Ni lo revisa ni rehace
    # lo apuntado, aunque sea provisional: sus cifras siguen sin revisar.
    formats_only = _apply_package_edit(food, fields, package_edit)
    refuse_impossible_figures(
        {k: fields.get(k, getattr(food, k)) for k in CIFRAS_DE_LA_FUENTE},
        fields.get("nutrient_basis", food.nutrient_basis),
        food.carb_convention,
    )
    if "name" in fields:
        if fields["name"] is None:
            # El único campo del patch donde `null` no significa nada: la
            # columna es NOT NULL y el nombre es por lo que se busca. Los demás
            # sí lo aceptan a propósito —desmedir un nutriente es legítimo, y es
            # la regla de que `NULL` no es `0`—, así que el rechazo va por
            # campo y no por la petición entera. Antes llegaba a `fold(None)`.
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="un alimento no puede quedarse sin nombre",
            )
        food.name = fields.pop("name")
        food.name_folded = fold(food.name)
    _patch_folded(food, fields)
    if "barcode" in fields:
        new_barcode = fields.pop("barcode") or None
        if new_barcode:
            await _refuse_a_taken_barcode(session, user_id, new_barcode, except_food_id=food.id)
        food.barcode = new_barcode
    _replace_lists(food, fields, payload)
    _olvidar_la_fuente_si_cambian_las_cifras(food, fields)
    for field, value in fields.items():
        setattr(food, field, value)
    if source_note is not None:
        food.source_note, food.source_kind = source_note, source_kind
    if {"name", "brand", "variant", "state"} & payload.model_fields_set:
        await _refuse_the_same_product(session, user_id, food)
    # Un provisional nunca tuvo una cifra cierta: lo apuntado con él se rehace
    # entero, todos sus días (`app/recompute.py`). Revisado, vuelve a congelar.
    recomputed = None
    if formats_only:
        record_change(session, food, user_id, "correct", before, mcp_operation_id=mcp_operation_id)
        return None
    if food.needs_review:
        recomputed = await _redo_entries(session, user_id, food)
    # Corregirlo es revisarlo: lo que trajo un chat deja de estar marcado. Desde
    # un chat también, porque antes de corregir enseña lo viejo y lo nuevo y
    # espera tu «vale» (instrucciones del MCP).
    food.needs_review = False
    verify(food, "user")
    record_change(
        session,
        food,
        user_id,
        "correct",
        before,
        mcp_operation_id=mcp_operation_id,
        redone_entries=recomputed,
    )
    return recomputed


def _apply_package_edit(food: Food, fields: dict, package_edit: PackageEdit | None) -> bool:
    """Aplica el cambio de formatos del chat, si lo hay, y dice si la corrección
    es **sólo** de formatos (#417): entonces ni lo revisa ni rehace lo apuntado,
    aunque sea provisional, porque sus cifras siguen sin revisar."""
    touched = set(fields) | ({"packages"} if package_edit is not None else set())
    if package_edit is not None:
        edit_packages(food, package_edit, fields.get("package_basis", food.package_basis))
    return bool(touched) and touched <= FORMAT_FIELDS


async def _redo_entries(session: AsyncSession, user_id: int, food: Food) -> int:
    """Rehace con las cifras nuevas todo lo apuntado con un provisional."""
    await session.flush()
    entries = list(
        await session.scalars(
            select(LogEntry).where(LogEntry.user_id == user_id, LogEntry.food_id == food.id)
        )
    )
    return rehacer_entradas(food, entries)


async def _refuse_the_same_product(session: AsyncSession, user_id: int, food: Food) -> None:
    """Salta con `SameProduct` si, corregido, el alimento es otro tuyo.

    Sólo entre lo tuyo: tener tu propia ficha de algo que también está en el
    catálogo es legítimo (la corriges tú). Sin autoflush, para que mirar no
    escriba a medias lo que quizá se rechaza.
    """
    with session.no_autoflush:
        others = await session.scalars(
            select(Food).where(
                Food.user_id == user_id,
                Food.id != food.id,
                Food.name_folded == food.name_folded,
                Food.brand_folded.is_(None)
                if food.brand_folded is None
                else Food.brand_folded == food.brand_folded,
            )
        )
        same = next((f for f in others if same_identity(f, food)), None)
    if same is not None:
        raise SameProduct(same)


def _patch_folded(food: Food, fields: dict) -> None:
    """La marca y el súper llevan su forma plegada al lado, para buscar."""
    if "brand" in fields:
        food.brand = fields.pop("brand") or None
        food.brand_folded = fold(food.brand) if food.brand else None
    if "retailer" in fields:
        retailer = fields.pop("retailer") or None
        food.retailer, food.retailer_folded = retailer, fold(retailer) if retailer else None


CIFRAS_DE_LA_FUENTE = ("kcal_100g", "protein_100g", "fat_100g", "carbs_100g", "fiber_100g")


def _olvidar_la_fuente_si_cambian_las_cifras(food: Food, fields: dict) -> None:
    """Decidido el 2026-12-06: corregir a mano una cifra nutricional borra
    `source_kind`.

    `source_kind` dice de dónde salen **las cifras** (Open Food Facts, la
    etiqueta, la web de la marca o del súper). Si las escribes tú encima, ya no
    salen de ahí, y seguir diciéndolo sería atribuirle a OFF o a la etiqueta un
    número que tecleaste: mejor `null` («nadie lo ha dicho») que una fuente
    falsa. Sólo cuenta si una cifra **cambia** de verdad —el formulario manda
    todas aunque toques una— y no cuentan el nombre, la marca, el código, las
    raciones, el hueso ni la base de las kcal: ninguno es una cifra de la fuente.
    """
    if any(k in fields and fields[k] != getattr(food, k) for k in CIFRAS_DE_LA_FUENTE):
        # La nota (`source_note`) se queda como estaba: #412 la borraba también,
        # y el usuario lo rechazó el 2026-12-08. No firma las cifras tecleadas:
        # `food_provenance.provenance_of` las da como tuyas y sin referencia.
        food.source_kind = None


@router.post("/{food_id}/confirm", response_model=FoodOut)
async def confirm_food(
    food_id: int,
    user_id: int = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> FoodOut:
    """Dar por buenas, sin cambiar nada, las cifras de un alimento que trajo un chat."""
    food = await _load(session, food_id, user_id)
    if food.user_id != user_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="food not found")
    before = snapshot(food)
    food.needs_review = False
    verify(food, "user")
    record_change(session, food, user_id, "confirm", before)
    await session.commit()
    await session.refresh(food, ["portions"])
    return to_food_out(food, user_id, await favorite_food_ids(session, user_id))


async def _load(session: AsyncSession, food_id: int, user_id: int) -> Food:
    food = (
        await session.execute(
            select(Food)
            # Sin `defer` aquí, a diferencia de la búsqueda: es una sola fila,
            # 1,7 KB no son nada, y una columna diferida en una sesión async
            # revienta en cuanto alguien la lea — una trampa esperando a que
            # `FoodOut` crezca.
            .options(selectinload(Food.portions))
            .where(Food.id == food_id, visible_foods(user_id))
        )
    ).scalar_one_or_none()
    if food is None:
        raise HTTPException(status_code=404, detail="food not found")
    return food
