"""Lectura del diario por fecha, compartida por REST y MCP.

Cada adaptador resuelve los objetivos de su lectura.
"""

from collections import defaultdict
from datetime import date

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .models import LogEntry
from .nutrition import sumar_nutrientes


async def read_food_entries(
    session: AsyncSession, user_id: int, first: date, last: date
) -> dict[date, list[LogEntry]]:
    entries = await session.scalars(
        select(LogEntry)
        .where(LogEntry.user_id == user_id, LogEntry.log_date.between(first, last))
        .order_by(LogEntry.log_date, LogEntry.logged_at, LogEntry.id)
    )
    by_day = defaultdict(list)
    for entry in entries:
        by_day[entry.log_date].append(entry)
    return by_day


async def read_food_day(session: AsyncSession, user_id: int, log_date: date):
    entries = (await read_food_entries(session, user_id, log_date, log_date)).get(log_date, [])
    totals, unknown = sumar_nutrientes(entries)
    return entries, totals, unknown
