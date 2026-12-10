"""`GET /activity`: la actividad de unos días, para la app (#430).

El mismo servicio que `get_activity` del chat (`app/activity_read.py`): sesiones
con su tiempo contado una vez, pasos y qué se sabe. Sólo lee.
"""

from datetime import UTC, date, datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from ..activity import activity_date
from ..activity_read import ActivityRange, ActivityReadRefused, read_activity
from ..auth import get_current_user
from ..db import get_session

router = APIRouter(prefix="/activity", tags=["activity"])


@router.get("", response_model=ActivityRange)
async def read(
    desde: date = Query(alias="from"),
    hasta: date | None = Query(default=None, alias="to"),
    user_id: int = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> ActivityRange:
    today = activity_date(datetime.now(UTC))
    try:
        return await read_activity(session, user_id, desde, hasta or today, today=today)
    except ActivityReadRefused as refused:
        raise HTTPException(status_code=422, detail=str(refused)) from refused
