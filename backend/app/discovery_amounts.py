"""Cuánto de cada candidato: una cantidad que se cuenta, no gramos al tanteo (#423).

El chat no puede proponer «100 g de skyr»: nadie come así. Propone lo que se
cuenta («un skyr», «dos cucharadas», «lo de siempre») y Fitit pone las cifras.
De dónde sale la cantidad, en este orden, sin inventar nada:

1. **La tuya** (`usual`): la que más repites de ese alimento en los últimos 90
   días (`repeated.most_repeated`, la misma moda que `/frequent`), con su medida
   si fue una («2 cda»). En la comida pedida, si se pidió una.
2. **Una unidad del envase** (`package`): el peso de una unidad que declara la
   etiqueta (`food_packages.unit_grams`, nunca el envase dividido entre unidades).
3. **Su ración** (`portion`): la porción por defecto del alimento.
4. **El envase entero, si es de una vez** (`package`): un yogur, una lata
   pequeña. «De una vez» es hasta `SINGLE_SERVE_MAX_G`; una bolsa de 500 g no lo
   es, y ahí no hay cantidad.

Si ninguna aplica, **no hay cantidad**: el candidato sale con `amount = null` y
`amount_unknown`, y el chat estima como en cualquier registro (regla 5). Las
macros de la cantidad las calcula `nutrition.macros_de`; nada se redondea ni se
cuenta aquí.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from .models import FoodPackage, LogEntry, Portion
from .repeated import most_repeated

USUAL_WINDOW_DAYS = 90  # la ventana de `/frequent`
USUAL_SCAN = 1500
SINGLE_SERVE_MAX_G = 250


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
        out[food.id] = (
            usual.get(food.id) or units.get(food.id) or portions.get(food.id) or _single_serve(food)
        )
    return out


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
    # Dos formatos con unidades de distinto peso (huevos M y L) no dicen cuánto
    # pesa «una unidad»: no se elige uno, se pasa a la siguiente fuente (#426),
    # igual que `log_food` pregunta en vez de adivinar.
    weights: dict[int, set[float]] = {}
    for food_id, unit_grams in rows:
        weights.setdefault(food_id, set()).add(unit_grams)
    return {
        food_id: Amount("unidad", 1, next(iter(ws)), "package")
        for food_id, ws in weights.items()
        if len(ws) == 1
    }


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


def _single_serve(food) -> Amount | None:
    grams = food.package_grams
    if grams is not None and 0 < grams <= SINGLE_SERVE_MAX_G:
        return Amount("unidad", 1, grams, "package")
    return None
