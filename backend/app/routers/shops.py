"""Las tiendas cercanas, para elegir dónde compras (docs/super-cercanos.md).

Sólo busca: la elección se guarda con `PATCH /targets`. Un POST aunque no escriba
nada, porque dónde estás va en el cuerpo y no en la dirección, que se registra.
"""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from ..auth import get_current_user
from ..db import get_session
from ..nearby import Unreachable, find_shops, nearby
from ..shops import shops_of

router = APIRouter(prefix="/shops", tags=["shops"])


class PlaceIn(BaseModel):
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)


class NearbyShopOut(BaseModel):
    name: str
    metres: int
    lat: float
    lon: float


class NearbyOut(BaseModel):
    shops: list[NearbyShopOut]


def get_shop_finder():
    """Quién pregunta al mapa. Dependencia para que los tests no salgan a la red,
    como `get_label_reader`."""
    return find_shops


@router.post("/nearby", response_model=NearbyOut)
async def shops_nearby(
    place: PlaceIn,
    session: AsyncSession = Depends(get_session),
    user_id: int = Depends(get_current_user),
    finder=Depends(get_shop_finder),
):
    mine = (await shops_of(session, user_id)).names
    try:
        found = await nearby(place.lat, place.lon, finder, mine)
    except Unreachable as exc:
        raise HTTPException(status_code=503, detail="No se ha podido buscar cerca.") from exc
    return NearbyOut(shops=[NearbyShopOut.model_validate(shop, from_attributes=True) for shop in found])
