"""Cuánto de cada candidato: una cantidad que se cuenta, no gramos al tanteo (#423).

El chat no puede proponer «100 g de skyr»: nadie come así. Propone lo que se
cuenta («un skyr», «dos cucharadas», «lo de siempre») y Fitit pone las cifras.
De dónde sale la cantidad, en este orden, sin inventar nada:

1. **La tuya** (`usual`): la que más repites de ese alimento en los últimos 90
   días (`repeated.most_repeated`, la misma moda que `/frequent`), con su medida
   si fue una («2 cda»). En la comida pedida, si se pidió una.
2. **Una unidad del envase** (`package`): el peso de una unidad que declara la
   etiqueta (`food_packages.unit_grams`, nunca el envase dividido entre unidades),
   si cabe en una vez (`serving_cap`).
3. **Su ración** (`portion`): la porción por defecto del alimento.
4. **El envase entero, si es de una vez** (`package`): un yogur, una lata
   pequeña. «De una vez» es hasta `serving_cap` y hasta `SINGLE_SERVE_MAX_KCAL`,
   y nunca un fiambre; una bolsa de 500 g no lo es, y ahí no hay cantidad.

Si ninguna aplica, **no hay cantidad**: el candidato sale con `amount = null` y
`amount_unknown`, y el chat estima como en cualquier registro (regla 5). Las
macros de la cantidad las calcula `nutrition.macros_de`; nada se redondea ni se
cuenta aquí.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

from sqlalchemy import and_, exists, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from .models import Food, FoodPackage, LogEntry, Portion
from .product_identity import COLD_CUT, food_words, state_of
from .repeated import most_repeated

USUAL_WINDOW_DAYS = 90  # la ventana de `/frequent`
USUAL_SCAN = 1500
# Cuánto pesa, como mucho, lo que se come de una vez (#426). Con un solo tope de
# 250 g, un paquete de jamón de 200 g y uno de café de 250 g salían como «1
# unidad». Por clase, porque un líquido pesa más por toma que un sólido:
# - Sólido, 150 g: el skyr (150), el yogur (125), las natillas, una lata de
#   atún (80), una barrita (≤ 60). Por encima —el queso de 200 g, el hummus de
#   240, las lentejas de 400— el envase es de varias veces.
# - Bebida, 350 g: una lata (330 ml) o un batido proteico (250-330 ml); un brik
#   de 1 l no.
# - Fiambre, nunca el envase entero: viene loncheado para varios bocadillos, y
#   ni el de 100 g se come de una vez.
# Una unidad declarada (`unit_grams`) pasa por el mismo tope: una «unidad» de
# 400 g es un dato de envase, no una ración. Lo que no cabe cae a la ración o a
# nada; nunca se recorta a un peso que nadie dijo. Lo tuyo (`usual`) y una
# ración guardada no tienen tope: son cantidades que alguien eligió.
SOLID_SERVE_MAX_G = 150
DRINK_SERVE_MAX_G = 350
# El peso solo no basta para el envase entero: 150 g de turrón (835 kcal), de
# chía (696) o de beicon (440) pesan lo que un skyr (#426). En el catálogo de
# producción, hasta ~300 kcal los envases pequeños son yogures, latas de pescado,
# flanes y barritas sueltas; por encima, tabletas, quesos y bolsas de aperitivo,
# que son de varias veces. Sin kcal no se sabe, y entonces no hay cantidad. No
# toca la unidad declarada por la etiqueta: ésa sí es una.
SINGLE_SERVE_MAX_KCAL = 300
# Una bebida se reconoce por su grupo de CIQUAL (06, «Aguas y bebidas») o, en el
# catálogo comercial, por la primera palabra del nombre: «batido de cacao» es una
# bebida y «queso fresco batido» no.
DRINK_GROUP = "06"
DRINK_WORDS = frozenset(
    {"batido", "bebida", "zumo", "leche", "refresco", "smoothie", "kefir", "horchata", "nectar"}
)


@dataclass(frozen=True)
class Amount:
    measure: str | None
    count: float | None
    grams: float
    source: str  # usual | package | portion
    with_bone: bool = False


async def practical_amounts(
    session: AsyncSession,
    user_id: int,
    foods: list,
    *,
    meal_slot: str | None,
    today: date,
) -> dict[int, Amount | None]:
    """La cantidad práctica de cada alimento, o `None`. Tres consultas fijas,
    sea cual sea el número de alimentos."""
    ids = [f.id for f in foods]
    if not ids:
        return {}
    usual = await _usual(session, user_id, ids, meal_slot, today)
    units = await _package_units(session, ids)
    portions = await _portions(session, user_id, ids)
    out: dict[int, Amount | None] = {}
    for food in foods:
        cap = serving_cap(food)
        unit = units.get(food.id)
        if unit is not None and not 0 < unit.grams <= cap:
            unit = None
        out[food.id] = (
            usual.get(food.id) or unit or portions.get(food.id) or _single_serve(food, cap)
        )
    return out


def serving_cap(food) -> float:
    """Lo más que pesa una vez de este alimento, según su clase (ver arriba)."""
    if (getattr(food, "group_code", None) or "").strip() == DRINK_GROUP:
        return DRINK_SERVE_MAX_G
    words = food_words(food.name)
    if words and words[0] in DRINK_WORDS:
        return DRINK_SERVE_MAX_G
    return SOLID_SERVE_MAX_G


def maybe_countable(user_id: int):
    """En SQL, lo que puede tener cantidad práctica sin historial. Sólo ordena
    qué filas se traen; la cantidad la decide `practical_amounts`, así que aquí
    basta con no dejarse ninguna."""
    drink = or_(
        func.trim(Food.group_code) == DRINK_GROUP,
        *(Food.name_folded.startswith(w) for w in sorted(DRINK_WORDS)),
    )
    small = or_(
        Food.package_grams <= SOLID_SERVE_MAX_G,
        and_(drink, Food.package_grams <= DRINK_SERVE_MAX_G),
    )
    return or_(
        and_(
            Food.package_grams > 0,
            small,
            Food.kcal_100g * Food.package_grams / 100 <= SINGLE_SERVE_MAX_KCAL,
        ),
        exists().where(
            FoodPackage.food_id == Food.id,
            FoodPackage.unit_grams > 0,
            FoodPackage.unit_grams <= DRINK_SERVE_MAX_G,
        ),
        exists().where(
            Portion.food_id == Food.id,
            Portion.is_default.is_(True),
            or_(Portion.user_id.is_(None), Portion.user_id == user_id),
        ),
    )


async def _usual(session, user_id, ids, meal_slot, today) -> dict[int, Amount]:
    rows = (
        await session.execute(
            select(
                LogEntry.food_id,
                LogEntry.measure,
                LogEntry.measure_count,
                LogEntry.grams,
                LogEntry.edible_grams,
            )
            .where(
                LogEntry.user_id == user_id,
                LogEntry.food_id.in_(ids),
                LogEntry.log_date >= today - timedelta(days=USUAL_WINDOW_DAYS),
                LogEntry.log_date <= today,
                *([LogEntry.meal_slot == meal_slot] if meal_slot else []),
            )
            .order_by(LogEntry.logged_at.desc(), LogEntry.id.desc())
            .limit(USUAL_SCAN)
        )
    ).all()
    by_food: dict[int, list] = {}
    for row in rows:
        by_food.setdefault(row.food_id, []).append(row)
    out = {}
    for food_id, entries in by_food.items():
        measure, count, grams = most_repeated(
            (e.measure, e.measure_count, e.grams) for e in entries
        )
        # Como se pesó la última vez, igual que `/frequent`: con hueso o sin él.
        out[food_id] = Amount(
            measure, count, grams, "usual", with_bone=entries[0].edible_grams is not None
        )
    return out


async def _package_units(session, ids) -> dict[int, Amount]:
    rows = (
        await session.execute(
            select(FoodPackage.food_id, FoodPackage.unit_grams)
            .where(FoodPackage.food_id.in_(ids), FoodPackage.unit_grams.is_not(None))
            .order_by(FoodPackage.food_id, FoodPackage.id)
        )
    ).all()
    out = {}
    for food_id, unit_grams in rows:
        out.setdefault(food_id, Amount("unidad", 1, unit_grams, "package"))
    return out


async def _portions(session, user_id, ids) -> dict[int, Amount]:
    rows = (
        await session.execute(
            select(Portion.food_id, Portion.label, Portion.grams)
            .where(
                Portion.food_id.in_(ids),
                Portion.is_default.is_(True),
                or_(Portion.user_id.is_(None), Portion.user_id == user_id),
            )
            # La tuya antes que la del catálogo.
            .order_by(Portion.food_id, Portion.user_id.is_(None), Portion.id)
        )
    ).all()
    out = {}
    for food_id, label, grams in rows:
        out.setdefault(food_id, Amount(label, 1, grams, "portion"))
    return out


def _single_serve(food, cap: float) -> Amount | None:
    if state_of(food)[0] == COLD_CUT:
        return None
    grams = food.package_grams
    if grams is None or not 0 < grams <= cap or food.kcal_100g is None:
        return None
    if food.kcal_100g * grams / 100 <= SINGLE_SERVE_MAX_KCAL:
        return Amount("unidad", 1, grams, "package")
    return None
