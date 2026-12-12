"""`GET /energy`: actividad, gasto y balance de unos días, para la app (#432).

El mismo cálculo que `energy` en `get_day`/`get_days` del chat: lee los días
alimentarios con `read_days` y les pone el balance con `with_energy`. Sólo lee.
"""

from datetime import date, datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, FiniteFloat
from sqlalchemy.ext.asyncio import AsyncSession

from .. import mcp_food
from ..activity import ACTIVITY_TIMEZONE
from ..auth import get_current_user
from ..db import get_session
from ..energy_balance import EnergyBalance, PreviewKcal
from ..nutrition import food_log_date

router = APIRouter(prefix="/energy", tags=["energy"])


class EnergyDay(BaseModel):
    date: date
    energy: EnergyBalance


@router.get("", response_model=list[EnergyDay])
async def read(
    desde: date = Query(alias="from"),
    hasta: date | None = Query(default=None, alias="to"),
    preview_kcal: FiniteFloat | None = Query(default=None, ge=0),
    user_id: int = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> list[EnergyDay]:
    now = datetime.now(ACTIVITY_TIMEZONE)
    food_today = food_log_date(now)
    if preview_kcal is not None and hasta != desde:
        raise HTTPException(status_code=422, detail="preview_kcal requires from and to on one day.")
    try:
        read = await mcp_food.read_days(session, user_id, desde, hasta or food_today, food_today)
    except mcp_food.McpRefused as refused:
        raise HTTPException(status_code=422, detail=str(refused)) from refused
    preview = None if preview_kcal is None else PreviewKcal(preview_kcal)
    days = await mcp_food.with_energy(session, user_id, read.days, as_of=now, preview=preview)
    return [EnergyDay(date=d.date, energy=d.energy) for d in days]
