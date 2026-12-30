"""Datos de varios días para las fases y el Resumen (#532)."""

import asyncio
from datetime import date, timedelta

from sqlalchemy import select

from app.db import get_session
from app.main import app
from app.models import ActivityBlock, Day, User, Workout


def dia(atras: int) -> str:
    return (date.today() - timedelta(days=atras)).isoformat()


def _alimento(client) -> int:
    resp = client.post("/foods", json={"name": "Comida de prueba", "kcal_100g": 100})
    return (resp.json() if resp.status_code == 201 else resp.json()["detail"]["food"])["id"]


def comer(client, kcal: float, atras: int, hora: int = 13, toma: str = "comida") -> None:
    # 100 kcal/100 g: los gramos son las kcal.
    resp = client.post(
        "/food-log",
        json={
            "food_id": _alimento(client),
            "grams": kcal,
            "meal_slot": toma,
            "logged_at": f"{dia(atras)}T{hora:02d}:00:00+01:00",
        },
    )
    assert resp.status_code == 201, resp.text


def comer_dia_entero(client, kcal: int, atras: int) -> None:
    """Tres comidas, que es lo que hace entero un día (`COMIDAS_MINIMAS`)."""
    for hora, toma in ((8, "desayuno"), (14, "comida"), (21, "cena")):
        comer(client, kcal / 3, atras, hora, toma)


def contar_carrera(client, atras: int) -> None:
    """Una sesión con un tramo y ninguna serie, como la deja el chat."""

    async def _crear():
        async for session in app.dependency_overrides[get_session]():
            user_id = await session.scalar(select(User.id))
            cuando = date.today() - timedelta(days=atras)
            day = await session.scalar(select(Day).where(Day.user_id == user_id, Day.date == cuando))
            if day is None:
                day = Day(user_id=user_id, date=cuando)
                session.add(day)
                await session.flush()
            workout = Workout(day_id=day.id, name="Correr")
            session.add(workout)
            await session.flush()
            session.add(
                ActivityBlock(
                    workout_id=workout.id, position=1, kind="run",
                    duration_min_s=1800, duration_max_s=1800, duration_exact=True,
                )
            )
            await session.commit()

    asyncio.run(_crear())
