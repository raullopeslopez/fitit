"""Las fases con nombre, inicio e historial (#477). La lógica, en `app/phases.py`."""

from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from .. import phases
from ..auth import get_current_user
from ..db import get_session
from ..schemas import Goal
from .targets import _user, hoy_civil, hoy_comida

router = APIRouter(prefix="/phases", tags=["phases"])


class PhaseIn(BaseModel):
    kind: Goal
    # Omitido, hoy. Con la misma fase que la actual y sin fecha no pasa nada:
    # volver a elegir lo que ya rige no empieza otra fase.
    started_on: date | None = None


class PhaseOut(BaseModel):
    kind: Goal
    started_on: date
    # `None` en la actual: sigue abierta.
    ended_on: date | None
    days: int
    # Primera y última pesada dentro de la fase. El cambio no es su resta: va de
    # media a media (`app/weight.py`), y sin dos medias no se sabe.
    start_kg: float | None
    end_kg: float | None
    change_kg: float | None
    # Días con algo apuntado y, de ellos, los enteros; sin contar hoy. La media
    # es sólo de los enteros, y sin ninguno es `None`, no cero.
    logged_days: int
    full_days: int
    kcal_per_day: int | None
    sessions: int
    # Comida cruzada con entreno: la media de los días que entrenaste y la de
    # los que no.
    kcal_training_days: int | None
    kcal_rest_days: int | None


class PhasesOut(BaseModel):
    current: PhaseOut | None
    # La más reciente primero.
    previous: list[PhaseOut]


async def _historial(session: AsyncSession, user_id: int) -> PhasesOut:
    actual, anteriores = await phases.historial(
        session, user_id, hoy=hoy_civil(), hoy_comida=hoy_comida()
    )
    return PhasesOut(
        current=PhaseOut(**vars(actual)) if actual else None,
        previous=[PhaseOut(**vars(f)) for f in anteriores],
    )


@router.get("", response_model=PhasesOut)
async def read_phases(
    user_id: int = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> PhasesOut:
    return await _historial(session, user_id)


@router.post("", response_model=PhasesOut, status_code=201)
async def start_phase(
    payload: PhaseIn,
    user_id: int = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> PhasesOut:
    """Empieza una fase (o corrige la actual). **No toca el objetivo** ni ningún
    día congelado: lo de antes sigue diciendo lo que decía."""
    user = await _user(session, user_id)
    if payload.started_on is None and user.goal == payload.kind:
        return await _historial(session, user_id)
    try:
        await phases.empezar(
            session, user, payload.kind, payload.started_on or hoy_civil(), hoy=hoy_civil()
        )
    except phases.FaseNoValida as e:
        raise HTTPException(status_code=422, detail=str(e)) from e
    await session.commit()
    return await _historial(session, user_id)
