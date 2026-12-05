"""Lectura de un día del diario, compartida por la API REST y el servidor MCP.

Los objetivos del día no están aquí: los resuelve la ruta REST, que es la única
que los enseña.
"""

from datetime import date

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .models import LogEntry
from .nutrition import sumar_nutrientes


async def read_food_day(session: AsyncSession, user_id: int, log_date: date):
    entries = list(
        await session.scalars(
            select(LogEntry)
            .where(LogEntry.user_id == user_id, LogEntry.log_date == log_date)
            .order_by(LogEntry.logged_at, LogEntry.id)
        )
    )
    totals, unknown = sumar_nutrientes(entries)
    return entries, totals, unknown
