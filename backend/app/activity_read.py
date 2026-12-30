"""Leer la actividad de unos días: sesiones, pasos y qué se sabe (#430).

Servicio común: lo usan `get_activity` (MCP) y `GET /api/activity` (REST).
Sólo lee. Reglas (docs/actividad.md §3–4):

- **Una sesión se cuenta una vez.** Con bloques, su tiempo es el de los bloques
  (`timed_by='blocks'`) y sus series son detalle; sin bloques, el que infieren las
  series (`'sets'`, `session_length`); sin ninguno de los dos, desconocido.
- **Lo que no está no es cero.** Un día sin fila de pasos tiene `steps=None`
  (`'missing'`); un día sin sesiones es `'none_recorded'`, no descanso.
- **Hoy no ha terminado** (`finished=False`): sus pasos aún se están contando.
- Días civiles, los mismos que pasos y peso; ninguno del futuro; como mucho
  `MAX_DAYS` por llamada. Tres consultas por rango, sin importar cuántos días.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Literal

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from .activity import ACTIVITY_CONTRACT
from .activity_log import BlockOut, block_out
from .activity_sets import SetOut, set_out
from .models import DailySteps, Day, SetEntry, Workout
from .session_length import workout_seconds

MAX_DAYS = 31


class ActivityReadRefused(ValueError):
    """Un rango que no se lee."""


class SessionRead(BaseModel):
    workout_id: int
    name: str | None
    source: str | None
    # Minutos [mín, máx]; null si no se puede decir.
    minutes: tuple[int, int] | None
    # 'blocks' (lo dicho, por tramos) · 'stated' (lo dicho en la app, el total) ·
    # 'sets' (inferido de sus series) · null.
    timed_by: Literal["blocks", "stated", "sets"] | None
    blocks: list[BlockOut]
    sets: int
    # Ejercicios de sus series, sin repetir, en orden: el detalle en una línea.
    exercises: list[str]
    # Las series una a una, sólo si se piden (`with_sets`); si no, null.
    set_list: list[SetOut] | None = None


class DayActivity(BaseModel):
    date: date
    finished: bool
    sessions: list[SessionRead]
    # 'recorded' si hay sesiones; 'none_recorded' no es descanso, es que no consta.
    activity_status: Literal["recorded", "none_recorded"]
    # Suma de las sesiones con duración conocida; null si ninguna la tiene.
    minutes: tuple[int, int] | None
    sessions_without_duration: int
    steps: int | None
    # 'synced' · 'counting' (hoy, todavía subiendo) · 'missing' (sin fila: desconocido).
    steps_status: Literal["synced", "counting", "missing"]
    steps_source: Literal["health_connect"] | None


class ActivityRange(BaseModel):
    contract: str = ACTIVITY_CONTRACT
    from_day: date
    to_day: date
    days: list[DayActivity]


def check_range(start: date, end: date, today: date) -> None:
    if end > today:
        raise ActivityReadRefused(f"can only read activity up to today ({today.isoformat()})")
    if start > end:
        raise ActivityReadRefused("the first day comes after the last one")
    if (end - start).days + 1 > MAX_DAYS:
        raise ActivityReadRefused(f"can read at most {MAX_DAYS} days at once")


def _session(workout: Workout, day: date, with_sets: bool = False) -> SessionRead:
    blocks = list(workout.blocks)
    if blocks:
        minutes = (
            sum(b.duration_min_s for b in blocks) // 60,
            sum(b.duration_max_s for b in blocks) // 60,
        )
        timed_by = "blocks"
    else:
        seconds = workout_seconds(workout, day)
        minutes = None if seconds is None else (round(seconds / 60),) * 2
        timed_by = (
            None if seconds is None else "sets" if workout.stated_seconds is None else "stated"
        )
    exercises = list(dict.fromkeys(s.exercise.name for s in workout.sets))
    return SessionRead(
        workout_id=workout.id,
        name=workout.name,
        source=workout.source,
        minutes=minutes,
        timed_by=timed_by,
        blocks=[block_out(b) for b in blocks],
        sets=len(workout.sets),
        exercises=exercises,
        set_list=[set_out(s, s.exercise) for s in workout.sets] if with_sets else None,
    )


async def read_activity(
    session: AsyncSession,
    user_id: int,
    start: date,
    end: date,
    *,
    today: date,
    with_sets: bool = False,
) -> ActivityRange:
    check_range(start, end, today)
    days = (
        await session.scalars(
            select(Day)
            .where(Day.user_id == user_id, Day.date >= start, Day.date <= end)
            .options(
                selectinload(Day.workouts).selectinload(Workout.blocks),
                selectinload(Day.workouts)
                .selectinload(Workout.sets)
                .selectinload(SetEntry.exercise),
            )
        )
    ).all()
    by_day = {d.date: d for d in days}
    steps = {
        row.date: row.steps
        for row in await session.scalars(
            select(DailySteps).where(
                DailySteps.user_id == user_id, DailySteps.date >= start, DailySteps.date <= end
            )
        )
    }

    out = []
    for n in range((end - start).days + 1):
        day = start + timedelta(days=n)
        workouts = sorted(by_day[day].workouts, key=lambda w: w.id) if day in by_day else []
        sessions = [_session(w, day, with_sets) for w in workouts]
        known = [s.minutes for s in sessions if s.minutes is not None]
        finished = day < today
        count = steps.get(day)
        out.append(
            DayActivity(
                date=day,
                finished=finished,
                sessions=sessions,
                activity_status="recorded" if sessions else "none_recorded",
                minutes=(sum(m[0] for m in known), sum(m[1] for m in known)) if known else None,
                sessions_without_duration=len(sessions) - len(known),
                steps=count,
                steps_status="missing" if count is None else ("synced" if finished else "counting"),
                steps_source=None if count is None else "health_connect",
            )
        )
    return ActivityRange(from_day=start, to_day=end, days=out)
