"""Diarios de muestra aislados por construcción de cualquier base de producción."""
from datetime import date, datetime, time, timedelta
from typing import Literal
from zoneinfo import ZoneInfo

from app.food_day import read_food_day
from app.models import Base, LogEntry, User
from app.nutrition import food_log_date
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

MADRID = ZoneInfo("Europe/Madrid")


class DailyCalories(BaseModel):
    food_date: date
    consumed_kcal: float | None
    status: Literal["complete", "empty", "incomplete"]


class DemoDiary:
    def __init__(self, issuer: str, subjects: list[str], first_day: date):
        if len(subjects) != 2 or len(set(subjects)) != 2 or not all(subjects):
            raise ValueError("Se requieren dos cuentas distintas del sandbox")
        self.users = {(issuer, subject): index for index, subject in enumerate(subjects, 1)}
        self.first_day = first_day
        self.engine = create_async_engine("sqlite+aiosqlite://")

    async def seed(self):
        async with self.engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        async with AsyncSession(self.engine) as session:
            for index in self.users.values():
                session.add(User(id=index, username=f"demo-{index}"))
            await session.flush()
            for offset in (0, 1):
                day = self.first_day + timedelta(days=offset)
                for user_id, kcal in [(1, 320.5), (1, 500.0), (2, 250.0), (2, None)]:
                    session.add(LogEntry(user_id=user_id, log_date=day,
                                         logged_at=datetime.combine(day, time(12), MADRID),
                                         food_name_snapshot="Muestra", grams=100, kcal=kcal))
            await session.commit()

    async def calories(self, issuer: str, subject: str, now: datetime) -> DailyCalories:
        user_id = self.users.get((issuer, subject))
        if user_id is None:
            raise ValueError("Cuenta sin diario de prueba vinculado")
        return await calories_for_user(self.engine, user_id, now)


async def calories_for_user(engine, user_id: int, now: datetime) -> DailyCalories:
    day = food_log_date(now.astimezone(MADRID))
    async with AsyncSession(engine) as session:
        entries, totals, unknown = await read_food_day(session, user_id, day)
    status = "empty" if not entries else "incomplete" if unknown["kcal"] else "complete"
    return DailyCalories(food_date=day, consumed_kcal=totals["kcal"], status=status)
