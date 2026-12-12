"""Balance energético de un día: lo comido frente a lo gastado (#432).

Lo comparten `get_day`/`get_days` (MCP) y `GET /api/energy` (REST), y no
escribe nada: ni congela objetivos ni los cambia. Magnitudes del servicio
(docs/actividad.md §8 y docs/energia-proyeccion.md):

- `target_difference_kcal` = comido − objetivo aceptado. Dice si te pasaste del
  objetivo; **no** es un superávit real (el objetivo ya lleva el ritmo dentro).
- `expenditure_kcal` = gasto total estimado de ese día (`daily_expenditure`): el
  gasto medio movido por la actividad del día frente a la habitual, o basal ×
  1,2 + actividad. Nunca gasto medio + todo el entreno.
- `balance_kcal` = comido − gasto del día. **Positivo: comiste más de lo que
  gastaste**; negativo: menos. Sólo con el día cerrado para el balance
  (`intake_completeness`, política B) y el gasto conocido; si no, `null` y
  `warnings` dice por qué.
- `scenario` (#445, #449) = comido hasta ahora − gasto **habitual**: «si el día
  acabara ahora y gastaras lo de costumbre». No es un pronóstico ni el balance,
  y no suma la actividad de hoy. Sale abierto o cerrado el día
  (`docs/energia-v2.md` §2).
- `projection` (#464) = escenario del día civil completo con la actividad
  registrada y la ingesta del escenario, calculado por projection/1.

Las estimaciones van en rango y redondeadas a 10 kcal: más precisión sería
inventada. El día alimentario D (corte 04:00) se empareja con el día civil D de
la actividad (§4).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime

from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from . import energy_basal, energy_net_activity, energy_projection
from .activity import activity_date
from .energy import ENERGY_METHOD, Estimate, daily_expenditure
from .energy_projection_contract import Basal, DayWindow, Projection, ScenarioIntake
from .energy_read import DayEnergy, active_baseline, read_energy
from .energy_scenario import Scenario, round10, scenario
from .intake_completeness import Completeness, intake_completeness
from .models import User
from .targets import Gasto, mifflin


def _range10(estimate: Estimate | None) -> tuple[int, int] | None:
    if estimate is None:
        return None
    return round10(estimate.low), round10(estimate.high)


# Por qué el día no cierra para el balance (`IntakeCompleteness.reasons`), como
# código de `warnings`. Se queda el nombre de antes donde significa lo mismo.
_CLOSE_WARNING = {"day_open": "food_day_not_finished"}


class ReferenceWeight(BaseModel):
    """El peso con el que se leyó el gasto habitual (#447, D5)."""

    kg: float
    # 'trend' (tendencia de las pesadas) · 'last' (la única) · None si no sale de tus pesadas.
    basis: str | None
    # La pesada más reciente en la que se apoya.
    date: date | None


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
    # ¿Lo apuntado es todo lo que comiste? declared (plan todo dicho) ·
    # inferred_from_meals (sin plan, ≥ 3 comidas) · unknown. Política B.
    intake_completeness: Completeness | None = None
    # Comido hasta ahora − gasto habitual. No es el balance ni un pronóstico.
    scenario: Scenario | None = None
    # El peso del gasto habitual, cómo salió y de cuándo.
    reference_weight: ReferenceWeight | None = None
    projection: Projection


@dataclass(frozen=True)
class FoodDay:
    """Lo que el balance necesita de un día alimentario."""

    date: date
    intake_kcal: float | None
    unknown_kcal: int
    meals: int
    target_kcal: float | None
    finished: bool
    has_entries: bool = True


@dataclass(frozen=True)
class PreviewKcal:
    """Las kcal del extra, desconocidas si alguna línea no se resolvió."""

    kcal: float | None


@dataclass(frozen=True)
class _Closure:
    """Lo que la política B necesita de la base para un día (`intake_completeness`)."""

    plan_meals: int = 0
    plan_said: int = 0
    plan_unknown: int = 0
    week_answered_no: bool = False


@dataclass(frozen=True)
class _Context:
    user: User
    gasto: Gasto
    baseline: Estimate | None
    baseline_days: int

    @property
    def mean_kcal(self) -> float | None:
        return self.gasto.kcal

    @property
    def mean_source(self) -> str | None:
        return self.gasto.source


async def _context(session: AsyncSession, user_id: int, today: date) -> _Context:
    # Import tardío: el router de objetivos importa medio mundo.
    from .routers.targets import _peso, gasto_medio

    user = await session.get(User, user_id)
    gasto = await gasto_medio(session, user, await _peso(session, user_id))
    base = await active_baseline(session, user_id, today=today)
    return _Context(user, gasto, base.estimate, base.days)


async def _closures(session: AsyncSession, user_id: int, first: date, last: date) -> dict[date, _Closure]:
    """El plan dicho y las semanas contestadas «No» de todo el rango, en dos
    lecturas: los mismos lectores que usa el gasto medido, para que el balance
    y el gasto medido digan lo mismo del mismo día."""
    from .routers.targets import _dias_sin_apuntar, _plan_dicho

    plan = await _plan_dicho(session, user_id, first, last)
    # `_dias_sin_apuntar` mira revisiones posteriores a `desde`: con `first`
    # entran todas las que cubren algún día del rango.
    week_no = await _dias_sin_apuntar(session, user_id, first)
    days = set(plan) | {d for d in week_no if first <= d <= last}
    return {
        d: _Closure(*plan.get(d, (0, 0, 0)), week_answered_no=d in week_no) for d in days
    }


def _reference_weight(gasto: Gasto) -> ReferenceWeight | None:
    if gasto.weight_kg is None:
        return None
    return ReferenceWeight(
        kg=round(gasto.weight_kg, 1), basis=gasto.weight_basis, date=gasto.weight_date
    )


def _basal(user: User, energy: DayEnergy) -> float | None:
    if None in (user.sex, user.height_cm, user.birth_year, energy.weight_kg):
        return None
    return mifflin(
        sex=user.sex,
        kg=energy.weight_kg,
        cm=user.height_cm,
        age=energy.date.year - user.birth_year,
    )


def _balance(
    food: FoodDay,
    energy: DayEnergy,
    ctx: _Context,
    closure: _Closure,
    *,
    window: DayWindow,
    basal: Basal,
    preview: PreviewKcal | None,
) -> EnergyBalance:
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
    expenditure = _range10(daily.estimate)
    expenditure_reasons = list(dict.fromkeys([*energy.gaps, *daily.reasons]))
    warnings = expenditure_reasons.copy()

    intake = food.intake_kcal
    closed = intake_completeness(
        meals_logged=food.meals,
        has_entries=food.has_entries,
        plan_meals=closure.plan_meals,
        plan_said=closure.plan_said,
        plan_unknown=closure.plan_unknown,
        week_answered_no=closure.week_answered_no,
        unknown_kcal=food.unknown_kcal,
        day_finished=food.finished,
    )
    warnings += [_CLOSE_WARNING.get(r, r) for r in closed.reasons]
    food_ok = closed.closed_for_balance and intake is not None

    balance = None
    if food_ok and daily.estimate is not None:
        balance = (
            round10(intake - daily.estimate.high),
            round10(intake - daily.estimate.low),
        )
    elif daily.estimate is None:
        warnings.append("expenditure_unknown")

    return EnergyBalance(
        sessions=len(energy.sessions),
        steps=energy.steps,
        active_kcal=_range10(active),
        active_coverage=energy.coverage,
        mean_expenditure_kcal=None if ctx.mean_kcal is None else round10(ctx.mean_kcal),
        mean_expenditure_source=ctx.mean_source,
        expenditure_kcal=expenditure,
        expenditure_method=daily.method,
        intake_kcal=None if intake is None else round(intake),
        target_difference_kcal=(
            None
            if intake is None or food.unknown_kcal or food.target_kcal is None
            else round(intake - food.target_kcal)
        ),
        balance_kcal=balance,
        warnings=list(dict.fromkeys(warnings)),
        intake_completeness=closed.completeness,
        scenario=scenario(
            intake_kcal=intake,
            unknown_kcal=food.unknown_kcal,
            has_entries=food.has_entries,
            target_kcal=food.target_kcal,
            # Sin redondear: el escenario redondea una sola vez.
            reference_kcal=ctx.mean_kcal,
            reference_source=ctx.mean_source,
            # D3 está en main (#447): el medido ya no cuenta como cero las
            # kcal desconocidas, así que no hay limitación que declarar (§4).
            reference_limitations=[],
            day_open=not food.finished,
        ),
        reference_weight=_reference_weight(ctx.gasto),
        projection=energy_projection.project_day(
            window=window,
            basal=basal,
            activity=energy_net_activity.net_activity(energy),
            intake=ScenarioIntake(
                registered_kcal=intake,
                has_entries=food.has_entries,
                unknown_kcal=food.unknown_kcal,
                kind="registered" if preview is None else "preview",
                extra_kcal=0 if preview is None else preview.kcal,
            ),
            closed_expenditure_kcal=expenditure,
            closure_reasons=expenditure_reasons,
        ),
    )


async def balance_days(
    session: AsyncSession,
    user_id: int,
    foods: list[FoodDay],
    *,
    as_of: datetime,
    preview: PreviewKcal | None = None,
) -> dict[date, EnergyBalance]:
    """Lee la actividad y el reposo del rango una sola vez, con un reloj común."""
    if not foods:
        return {}
    first, last = foods[0].date, foods[-1].date
    today = activity_date(as_of)
    ctx = await _context(session, user_id, today)
    closures = await _closures(session, user_id, first, last)
    energy = await read_energy(session, user_id, first, last, today=today)
    by_day = {e.date: e for e in energy.days}
    windows = {day.date: energy_basal.day_window(day.date, as_of) for day in energy.days}
    basal = await energy_basal.read_bmr_days(session, ctx.user, energy.days, windows=windows)
    return {
        food.date: _balance(
            food,
            by_day[food.date],
            ctx,
            closures.get(food.date, _Closure()),
            window=windows[food.date],
            basal=basal[food.date],
            preview=preview,
        )
        for food in foods
    }
