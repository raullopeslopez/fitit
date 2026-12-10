"""El gasto activo de unos días, leído de la base (#431).

Junta lo que lee `activity_read` (sesiones con su tiempo contado una vez, pasos)
con el peso **a la fecha de cada día** (`weight_on`: nunca una pesada
posterior) y lo pasa por el motor puro de `energy.py`. Sólo lee.

`active_baseline` es la actividad habitual: la media de los días **completos**
de las cuatro semanas anteriores. Es lo que permite decir «hoy te moviste más
que de costumbre» sin sumar el día entero a un gasto medio que ya contiene tu
actividad de siempre (#432 la usa para el gasto del día).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .activity import WEIGHT_MAX_AGE, weight_on
from .activity_read import read_activity
from .energy import (
    ENERGY_METHOD,
    Estimate,
    blocks_energy,
    day_active,
    sets_session_energy,
    steps_energy,
)
from .models import BodyWeight

# La ventana de lo habitual: la misma que el gasto medido de `targets`.
BASELINE_DAYS = 28


def _kcal(estimate: Estimate | None) -> tuple[int, int] | None:
    return None if estimate is None else (round(estimate.low), round(estimate.high))


class SessionEnergy(BaseModel):
    workout_id: int
    kcal: tuple[int, int] | None
    assumptions: list[str]


class DayEnergy(BaseModel):
    date: date
    method: str = ENERGY_METHOD
    weight_kg: float | None
    weight_on: date | None
    # Gasto activo neto sobre reposo [mín, máx]; null sin peso.
    active_kcal: tuple[int, int] | None
    steps: int | None
    steps_kcal: int | None
    sessions: list[SessionEnergy]
    # complete · partial (es un suelo: falta algo) · none.
    coverage: str
    gaps: list[str]
    assumptions: list[str]


class EnergyRange(BaseModel):
    method: str = ENERGY_METHOD
    days: list[DayEnergy]


async def _weighings(session: AsyncSession, user_id: int, start: date, end: date):
    rows = await session.execute(
        select(BodyWeight.measured_on, BodyWeight.kg).where(
            BodyWeight.user_id == user_id,
            BodyWeight.measured_on >= start - WEIGHT_MAX_AGE,
            BodyWeight.measured_on <= end,
        )
    )
    return [(d, kg) for d, kg in rows.all()]


async def read_energy(
    session: AsyncSession, user_id: int, start: date, end: date, *, today: date
) -> EnergyRange:
    activity = await read_activity(session, user_id, start, end, today=today)
    weighings = await _weighings(session, user_id, start, end)
    out = []
    for day in activity.days:
        found = weight_on(weighings, day.date)
        kg, measured = (None, None) if found is None else found
        sessions = []
        estimates = []
        without = 0
        # Todos los bloques del día a la vez: los pasos que ya cuentan salen de
        # un mismo presupuesto, los registrados (#446).
        blocks = [b.model_dump() for s in day.sessions if s.timed_by == "blocks" for b in s.blocks]
        flat = iter(blocks_energy(blocks, kg, day.steps))
        for s in day.sessions:
            if s.timed_by == "blocks":
                parts = [next(flat) for _ in s.blocks]
                e = None if kg is None else sum(parts[1:], parts[0])
            else:
                e = sets_session_energy(s.minutes[0] if s.minutes else None, kg)
                if s.minutes is None:
                    without += 1
            if e is not None:
                estimates.append(e)
            sessions.append(
                SessionEnergy(
                    workout_id=s.workout_id,
                    kcal=_kcal(e),
                    assumptions=list(e.assumptions) if e else [],
                )
            )
        active = day_active(
            steps=day.steps,
            sessions=estimates,
            sessions_without_duration=without,
            kg=kg,
            finished=day.finished,
        )
        steps = steps_energy(day.steps, kg)
        out.append(
            DayEnergy(
                date=day.date,
                weight_kg=kg,
                weight_on=measured,
                active_kcal=_kcal(active.estimate),
                steps=day.steps,
                steps_kcal=None if steps is None else round(steps.low),
                sessions=sessions,
                coverage=active.coverage,
                gaps=active.gaps,
                assumptions=list(active.estimate.assumptions) if active.estimate else [],
            )
        )
    return EnergyRange(days=out)


@dataclass(frozen=True)
class Baseline:
    estimate: Estimate | None
    days: int


async def active_baseline(session: AsyncSession, user_id: int, *, today: date) -> Baseline:
    """La actividad habitual: media de los días completos de las 4 semanas
    anteriores a hoy (hoy no: no ha terminado)."""
    start = today - timedelta(days=BASELINE_DAYS)
    energy = await read_energy(session, user_id, start, today - timedelta(days=1), today=today)
    complete = [d.active_kcal for d in energy.days if d.coverage == "complete" and d.active_kcal]
    if not complete:
        return Baseline(None, 0)
    n = len(complete)
    return Baseline(
        Estimate(
            sum(k[0] for k in complete) / n,
            sum(k[1] for k in complete) / n,
            ENERGY_METHOD,
            ("baseline",),
        ),
        n,
    )
