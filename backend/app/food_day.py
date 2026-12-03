"""Lectura compartida del diario. Los objetivos se resuelven en la ruta REST."""
from datetime import date

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .models import LogEntry
from .nutrition import sumar_nutrientes


async def read_food_day(session: AsyncSession, user_id: int, log_date: date):
    result = await session.scalars(
        select(LogEntry)
        .where(LogEntry.user_id == user_id, LogEntry.log_date == log_date)
        .order_by(LogEntry.logged_at, LogEntry.id)
    )
    entries = result.all()
    totals, unknown = sumar_nutrientes(entries)
    return entries, totals, unknown
