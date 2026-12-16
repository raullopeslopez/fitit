"""Candidatos para una pregunta: `POST /foods/discover` (#421).

`POST` y no `GET` porque la pregunta lleva rangos, listas y lotes que no caben
bien en una query string; **no escribe nada** (docs/descubrimiento.md §5), y
un escenario lo comprueba contando filas antes y después. El chat llega al mismo
servicio por `discover_foods` (#423).
"""

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from ..auth import get_current_user
from ..db import get_session
from ..discovery_metrics import measure
from ..food_alternatives import AlternativesBatchIn, AlternativesOut, alternatives
from ..food_discovery import (
    DiscoverBatchIn,
    DiscoverBatchOut,
    DiscoverIn,
    DiscoverOut,
    discover,
    discover_batch,
)

router = APIRouter(prefix="/foods", tags=["foods"])


@router.post("/discover", response_model=DiscoverOut)
async def discover_foods(
    q: DiscoverIn,
    user_id: int = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> DiscoverOut:
    async with measure(session, "rest_discover") as probe:
        return probe.answer(await discover(session, user_id, q))


@router.post("/discover/batch", response_model=DiscoverBatchOut)
async def discover_foods_batch(
    batch: DiscoverBatchIn,
    user_id: int = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> DiscoverBatchOut:
    async with measure(session, "rest_batch") as probe:
        return probe.answer(await discover_batch(session, user_id, batch))


@router.post("/discover/alternatives", response_model=AlternativesOut)
async def discover_alternatives(
    batch: AlternativesBatchIn,
    user_id: int = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
) -> AlternativesOut:
    """Lo mismo que `discover_foods` en el chat, para la app: misma función."""
    async with measure(session, "rest_alternatives") as probe:
        return probe.answer(await alternatives(session, user_id, batch))
