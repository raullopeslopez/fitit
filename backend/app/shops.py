"""Dónde compras: tus tiendas, en orden, con la principal delante.

Se eligen una vez (Tú → Ajustes → Dónde compras) y las usan la lista de la compra,
la voz y el chat. Ninguna cadena va escrita en la app (docs/super-cercanos.md): lo
que sabe de cada una son sus marcas blancas, en `product_identity.py`.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from .activity import ACTIVITY_TIMEZONE
from .models import Food, LogEntry, User
from .naming import fold_exercise_name as fold
from .nutrition import food_log_date
from .product_identity import CHAINS, chain_of

MAX_SHOPS = 8
MAX_NAME = 60
# Quien no ha dicho dónde compra ya lo dice en su diario: una cadena que sale en
# al menos cinco días de los últimos sesenta es una de sus tiendas. Con menos no
# se adivina.
DIARY_DAYS = 60
DIARY_TIMES = 5


@dataclass(frozen=True)
class Shops:
    names: list[str]
    # Deducidas del diario, no dichas: la pantalla y el chat lo cuentan.
    from_diary: bool = False


def clean(names: list[str]) -> list[str]:
    """Sin huecos ni repetidas, y cada cadena con su nombre de siempre."""
    kept: dict[str, str] = {}
    for raw in names:
        name = " ".join(raw.split())
        if name:
            kept.setdefault(fold(name), CHAINS.get(fold(name), name))
    return list(kept.values())


def shop_of(food, shops: list[str]) -> str | None:
    """La tienda que vende este producto, si su marca lo dice: una tuya, u otra
    cadena si es su marca blanca. `None`: se compra en cualquiera."""
    chain = chain_of(food)
    if chain:
        return next((s for s in shops if fold(s) == fold(chain)), chain)
    brand = getattr(food, "brand_folded", None)
    return next((s for s in shops if fold(s) == brand), None) if brand else None


async def shops_of(session: AsyncSession, user_id: int) -> Shops:
    """Lo que elegiste; y si nunca has elegido, lo que dice tu diario."""
    chosen = await session.scalar(select(User.shops).where(User.id == user_id))
    if chosen is not None:
        return Shops(chosen)
    return await _from_diary(session, user_id)


async def _from_diary(session: AsyncSession, user_id: int) -> Shops:
    today = food_log_date(datetime.now(ACTIVITY_TIMEZONE))
    rows = await session.execute(
        select(Food.brand_folded, Food.retailer, LogEntry.log_date)
        .join(Food, Food.id == LogEntry.food_id)
        .where(
            LogEntry.user_id == user_id,
            LogEntry.log_date >= today - timedelta(days=DIARY_DAYS),
            or_(Food.brand_folded.is_not(None), Food.retailer.is_not(None)),
        )
        .distinct()
    )
    days: dict[str, set] = defaultdict(set)
    for row in rows:
        chain = chain_of(row)
        if chain:
            days[chain].add(row.log_date)
    names = sorted((c for c, d in days.items() if len(d) >= DIARY_TIMES), key=lambda c: (-len(days[c]), c))
    return Shops(names[:MAX_SHOPS], from_diary=bool(names))
