"""Balance energético de un día: lo comido frente a lo gastado (#432).

Lo comparten `get_day`/`get_days` (MCP) y `GET /api/energy` (REST), y no
escribe nada: ni congela objetivos ni los cambia. Tres cifras que **no** son lo
mismo y no se mezclan (docs/actividad.md §8):

- `target_difference_kcal` = comido − objetivo aceptado. Dice si te pasaste del
  objetivo; **no** es un superávit real (el objetivo ya lleva el ritmo dentro).
- `expenditure_kcal` = gasto total estimado de ese día (`daily_expenditure`): el
  gasto medio movido por la actividad del día frente a la habitual, o basal ×
  1,2 + actividad. Nunca gasto medio + todo el entreno.
- `balance_kcal` = comido − gasto del día. **Positivo: comiste más de lo que
  gastaste**; negativo: menos. Sólo con el día terminado, la comida completa y
  el gasto conocido; si no, `null` y `warnings` dice por qué.

Las estimaciones van en rango y redondeadas a 10 kcal: más precisión sería
inventada. El día alimentario D (corte 04:00) se empareja con el día civil D de
la actividad (§4).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from .energy import ENERGY_METHOD, Estimate, daily_expenditure
from .energy_read import DayEnergy, active_baseline, read_energy
from .models import User
from .targets import dia_completo, mifflin


def _round10(value: float) -> int:
    return int(round(value / 10.0)) * 10


def _range10(estimate: Estimate | None) -> tuple[int, int] | None:
    if estimate is None:
        return None
    return _round10(estimate.low), _round10(estimate.high)


class EnergyBalance(BaseModel):
    method: str = ENERGY_METHOD
    # Lo que se hizo (de get_activity, en corto).
    sessions: int
    steps: int | None
    # Gasto activo neto sobre reposo [mín, máx]; complete · partial · none.
    active_kcal: tuple[int, int] | None
    active_coverage: str
    # Gasto medio de referencia (el de la propuesta de objetivo).
    mean_expenditure_kcal: int | None
    mean_expenditure_source: str | None
    # Gasto total de ese día [mín, máx] y cómo salió (mean_adjusted · basal_plus_active).
    expenditure_kcal: tuple[int, int] | None
    expenditure_method: str | None
    intake_kcal: int | None
    # Comido − objetivo aceptado. No es un superávit.
    target_difference_kcal: int | None
    # Comido − gasto del día [mín, máx]. Positivo: más comido que gastado.
    balance_kcal: tuple[int, int] | None
    balance_sign: str = "intake_minus_expenditure"
    warnings: list[str]


@dataclass(frozen=True)
class FoodDay:
    """Lo que el balance necesita de un día alimentario."""

    date: date
    intake_kcal: float | None
    unknown_kcal: int
    meals: int
    target_kcal: float | None
    finished: bool


@dataclass(frozen=True)
class _Context:
    user: User
    mean_kcal: float | None
    mean_source: str | None
    baseline: Estimate | None
    baseline_days: int


async def _context(session: AsyncSession, user_id: int, today: date) -> _Context:
    # Import tardío: el router de objetivos importa medio mundo.
    from .routers.targets import _peso, gasto_medio

    user = await session.get(User, user_id)
    gasto = await gasto_medio(session, user, await _peso(session, user_id))
    base = await active_baseline(session, user_id, today=today)
    return _Context(user, gasto.kcal, gasto.source, base.estimate, base.days)


def _basal(user: User, energy: DayEnergy) -> float | None:
    if None in (user.sex, user.height_cm, user.birth_year, energy.weight_kg):
        return None
    return mifflin(
        sex=user.sex,
        kg=energy.weight_kg,
        cm=user.height_cm,
        age=energy.date.year - user.birth_year,
    )


def _balance(food: FoodDay, energy: DayEnergy, ctx: _Context) -> EnergyBalance:
    warnings = list(energy.gaps)
    active = None if energy.active_kcal is None else Estimate(*energy.active_kcal, ENERGY_METHOD)
    daily = daily_expenditure(
        mean_kcal=ctx.mean_kcal,
        mean_source=ctx.mean_source,
        basal=_basal(ctx.user, energy),
        active_day=active,
        active_mean=ctx.baseline,
        day_complete=energy.coverage == "complete",
        baseline_days=ctx.baseline_days,
    )
    warnings += [r for r in daily.reasons if r not in warnings]

    intake = food.intake_kcal
    if not food.finished:
        warnings.append("food_day_not_finished")
    if food.unknown_kcal:
        warnings.append("intake_has_unknown_kcal")
    if not dia_completo(food.meals):
        warnings.append("intake_maybe_incomplete")
    food_ok = food.finished and not food.unknown_kcal and dia_completo(food.meals) and intake is not None

    balance = None
    if food_ok and daily.estimate is not None:
        balance = (
            _round10(intake - daily.estimate.high),
            _round10(intake - daily.estimate.low),
        )
    elif daily.estimate is None:
        warnings.append("expenditure_unknown")

    return EnergyBalance(
        sessions=len(energy.sessions),
        steps=energy.steps,
        active_kcal=_range10(active),
        active_coverage=energy.coverage,
        mean_expenditure_kcal=None if ctx.mean_kcal is None else _round10(ctx.mean_kcal),
        mean_expenditure_source=ctx.mean_source,
        expenditure_kcal=_range10(daily.estimate),
        expenditure_method=daily.method,
        intake_kcal=None if intake is None else round(intake),
        target_difference_kcal=(
            None
            if intake is None or food.unknown_kcal or food.target_kcal is None
            else round(intake - food.target_kcal)
        ),
        balance_kcal=balance,
        warnings=list(dict.fromkeys(warnings)),
    )


async def balance_days(
    session: AsyncSession, user_id: int, foods: list[FoodDay], *, today: date
) -> dict[date, EnergyBalance]:
    """El balance de varios días seguidos, con una lectura de actividad para
    todos (no una por día). `today` es el día civil de hoy."""
    if not foods:
        return {}
    first, last = foods[0].date, foods[-1].date
    ctx = await _context(session, user_id, today)
    energy = await read_energy(session, user_id, first, last, today=today)
    by_day = {e.date: e for e in energy.days}
    return {
        food.date: _balance(food, by_day[food.date], ctx) for food in foods
    }
