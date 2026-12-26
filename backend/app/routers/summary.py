"""El Resumen en un pedido (#532). La lógica, en `app/summary.py`."""

from datetime import date

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from .. import summary
from ..auth import get_current_user
from ..db import get_session
from .phases import PhaseOut, _historial
from .targets import hoy_civil

router = APIRouter(prefix="/summary", tags=["summary"])


class WeighInOut(BaseModel):
    measured_on: date
    kg: float
    # Tu media aquel día; `None`, si no había otra pesada cerca.
    average_kg: float | None


class WeightOut(BaseModel):
    # La media de ahora y de cuántas pesadas sale. Con una sola, `None`.
    kg: float | None
    averaged: int
    # Contra la media de `since`; `None` si aún no hay dos que comparar.
    change_kg: float | None
    since: date | None
    last: WeighInOut | None
    weigh_ins: list[WeighInOut]


class WeekOut(BaseModel):
    start: date
    kcal_per_day: int | None
    sessions: int
    steps_per_day: int | None


class PeriodOut(BaseModel):
    """Hasta ayer: 28 días, o los que lleve la fase. Cero, el día que empieza."""

    start: date
    days: int
    # Sólo de los días enteros (`full_days`).
    kcal_per_day: int | None
    full_days: int
    sessions: int | None
    # Las cuatro semanas de antes, si eran de esta misma fase.
    previous_sessions: int | None
    steps_per_day: int | None
    previous_steps_per_day: int | None
    weeks: list[WeekOut]


class SummaryOut(BaseModel):
    phase: PhaseOut | None
    weight: WeightOut
    period: PeriodOut
    # La más reciente primero.
    previous: list[PhaseOut]


def _pesada(m: summary.Media) -> WeighInOut:
    return WeighInOut(measured_on=m.dia, kg=m.kg, average_kg=m.media)


@router.get("", response_model=SummaryOut)
async def read_summary(
    user_id: int = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> SummaryOut:
    hoy = hoy_civil()
    fases = await _historial(session, user_id)
    desde = fases.current.started_on if fases.current else None
    peso = await summary.peso(session, user_id, desde, hoy)
    periodo = await summary.periodo(session, user_id, desde, hoy)
    return SummaryOut(
        phase=fases.current,
        weight=WeightOut(
            kg=peso.kg,
            averaged=peso.averaged,
            change_kg=peso.change_kg,
            since=peso.since,
            last=_pesada(peso.last) if peso.last else None,
            weigh_ins=[_pesada(m) for m in peso.weigh_ins],
        ),
        period=PeriodOut(
            **{k: v for k, v in vars(periodo).items() if k != "weeks"},
            weeks=[WeekOut(**vars(s)) for s in periodo.weeks],
        ),
        previous=fases.previous,
    )
