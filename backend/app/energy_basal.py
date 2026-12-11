"""Interfaz de #461. E3.0 la publica para poder inyectar fixtures antes del fan-out."""
from datetime import date, datetime

from sqlalchemy.ext.asyncio import AsyncSession

from .energy_projection_contract import Basal, DayWindow
from .energy_read import DayEnergy
from .models import User


def day_window(day: date, as_of: datetime) -> DayWindow:
    raise NotImplementedError("#461")


async def read_bmr_days(
    session: AsyncSession, user: User, days: list[DayEnergy], *, windows: dict[date, DayWindow]
) -> dict[date, Basal]:
    raise NotImplementedError("#461")
