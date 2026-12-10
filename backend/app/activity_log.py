"""Apuntar, corregir y retirar actividad resumida (#429, docs/actividad.md §5).

El servicio es de dominio, no del chat: recibe un usuario y el contrato de
`app/activity.py`, y no sabe de tokens ni de `request_id`. El MCP
(`mcp_activity.py`) le pone delante la idempotencia y los permisos; una ruta
REST, el día que haga falta, le pondría los suyos.

Lo que garantiza:

- Una sesión es un `Workout` del `Day` de siempre, con bloques; **nunca** series.
- No se fusiona por parecido. Si el día ya tiene entrenos, se pregunta
  (`PossibleDuplicate`); quien llama decide sesión nueva o unirse a una.
- Corregir y retirar sólo tocan bloques, sólo del propio usuario, y dejan el
  antes y el después en `activity_changes`. Las series no se tocan nunca.
- **No** llama a `hidrato_al_entreno`: mover el hidrato del plan es para quien
  entrena ahora; una sesión contada a toro pasado no tiene esa semántica.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date, timedelta

from pydantic import BaseModel
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from .activity import ACTIVITY_CONTRACT, ActivityBlockIn, ActivitySessionIn
from .models import ActivityBlock, ActivityChange, Day, SetEntry, Workout

# Hasta cuándo atrás se puede contar una sesión. Más que la comida (7 días):
# «la semana pasada fui dos veces a correr» es normal; un año atrás ya no es
# registro, es arqueología.
MAX_DAYS_BACK = 30

KIND_NAMES = {"strength": "fuerza", "walk": "andar", "run": "correr", "cardio": "cardio"}


class ActivityRefused(ValueError):
    """Lo que no se apunta, con un mensaje para quien lo pidió."""


@dataclass(frozen=True)
class ExistingWorkout:
    workout_id: int
    name: str | None
    sets: int
    blocks: int


class PossibleDuplicate(ActivityRefused):
    """El día ya tiene entrenos: puede ser la misma sesión. Se pregunta."""

    def __init__(self, day: date, existing: list[ExistingWorkout]):
        self.day = day
        self.existing = existing
        listed = "; ".join(
            f"workout_id {w.workout_id} \"{w.name or 'sin nombre'}\" "
            f"with {w.sets} sets and {w.blocks} blocks"
            for w in existing
        )
        super().__init__(
            f"{day.isoformat()} already has: {listed}. If it is the same session, "
            "log it again with that workout_id; if it is another one, log it again "
            "with confirm_new_session: true. Ask the user which."
        )


# --- Lo que se devuelve ----------------------------------------------------------


class BlockOut(BaseModel):
    id: int
    kind: str
    label: str | None
    minutes: tuple[int, int]
    duration_exact: bool
    speed_kmh: tuple[float, float] | None
    distance_km: float | None
    incline_pct: float | None
    intensity: str | None
    in_step_count: bool | None
    note: str | None


class SessionOut(BaseModel):
    workout_id: int
    day: date
    name: str | None
    # 'chat' o null (no consta: lo que se apuntó antes de #427 o en la app).
    source: str | None
    # logged · attached · corrected · retired
    status: str
    blocks: list[BlockOut]
    # Series del detalle (las de la app). Se cuentan, no se tocan.
    sets: int
    # Minutos de los bloques [mín, máx]; null sin bloques.
    total_minutes: tuple[int, int] | None


def block_out(b: ActivityBlock) -> BlockOut:
    speed = None if b.speed_min_kmh is None else (b.speed_min_kmh, b.speed_max_kmh)
    return BlockOut(
        id=b.id,
        kind=b.kind,
        label=b.label,
        minutes=(b.duration_min_s // 60, b.duration_max_s // 60),
        duration_exact=b.duration_exact,
        speed_kmh=speed,
        distance_km=b.distance_km,
        incline_pct=b.incline_pct,
        intensity=b.intensity,
        in_step_count=b.in_step_count,
        note=b.note,
    )


def _snapshot(blocks: list[ActivityBlock]) -> str:
    """Los bloques tal como quedan, para `activity_changes`."""
    return json.dumps(
        [block_out(b).model_dump(exclude={"id"}) for b in blocks], ensure_ascii=False
    )


async def _session_out(session: AsyncSession, workout: Workout, status: str) -> SessionOut:
    await session.flush()
    blocks = list(
        await session.scalars(
            select(ActivityBlock)
            .where(ActivityBlock.workout_id == workout.id)
            .order_by(ActivityBlock.position)
        )
    )
    sets = await session.scalar(
        select(func.count()).select_from(SetEntry).where(SetEntry.workout_id == workout.id)
    )
    day = await session.get(Day, workout.day_id)
    total = (
        (sum(b.duration_min_s for b in blocks) // 60, sum(b.duration_max_s for b in blocks) // 60)
        if blocks
        else None
    )
    return SessionOut(
        workout_id=workout.id,
        day=day.date,
        name=workout.name,
        source=workout.source,
        status=status,
        blocks=[block_out(b) for b in blocks],
        sets=sets or 0,
        total_minutes=total,
    )


# --- Comprobaciones ----------------------------------------------------------------


def check_day(day: date, today: date) -> None:
    """Sólo lo hecho: nada del futuro (un plan no es una sesión) ni de muy atrás."""
    if day > today:
        raise ActivityRefused(
            f"can only log activity up to today ({today.isoformat()}): "
            "a planned session is not a done one"
        )
    if day < today - timedelta(days=MAX_DAYS_BACK):
        raise ActivityRefused(f"can only log activity from {MAX_DAYS_BACK} days ago")


async def _owned_workout(session: AsyncSession, user_id: int, workout_id: int) -> Workout:
    """El entreno, sólo si es de este usuario. Ajeno o inexistente, lo mismo.

    Bloquea antes su día (`_lock_day`) y lo carga después: lo que se lee es lo
    que quedó tras cualquier otra escritura de ese día, no lo de antes.
    """
    day = await session.scalar(
        select(Day.date)
        .join(Workout, Workout.day_id == Day.id)
        .where(Workout.id == workout_id, Day.user_id == user_id)
    )
    if day is not None:
        await _lock_day(session, user_id, day)
    workout = await session.scalar(
        select(Workout)
        .join(Day, Workout.day_id == Day.id)
        .where(Workout.id == workout_id, Day.user_id == user_id)
        .options(selectinload(Workout.day), selectinload(Workout.blocks))
        .execution_options(populate_existing=True)
    )
    if workout is None:
        raise ActivityRefused(f"workout {workout_id} was not found")
    return workout


async def existing_workouts(session: AsyncSession, user_id: int, day: date) -> list[ExistingWorkout]:
    rows = (
        await session.execute(
            select(
                Workout.id,
                Workout.name,
                select(func.count())
                .where(SetEntry.workout_id == Workout.id)
                .scalar_subquery(),
                select(func.count())
                .where(ActivityBlock.workout_id == Workout.id)
                .scalar_subquery(),
            )
            .join(Day, Workout.day_id == Day.id)
            .where(Day.user_id == user_id, Day.date == day)
            .order_by(Workout.id)
        )
    ).all()
    return [ExistingWorkout(*row) for row in rows]


async def _lock_day(session: AsyncSession, user_id: int, day: date) -> None:
    """Una escritura de actividad a la vez por usuario y día, hasta el commit.

    Sin esto, dos llamadas distintas a la vez ven el mismo día vacío: ninguna
    pregunta por el posible duplicado, y la segunda choca con la clave única de
    `days` (#433, tests/pg). Con el bloqueo, la segunda espera, ve la sesión de
    la primera y pregunta. SQLite (los tests) no tiene concurrencia: no hace falta.
    """
    if session.bind.dialect.name == "postgresql":
        await session.execute(
            text("SELECT pg_advisory_xact_lock(:user_id, :day)"),
            {"user_id": user_id, "day": day.toordinal()},
        )


def default_name(blocks: list[ActivityBlockIn]) -> str:
    """«Fuerza + andar + correr»: lo que hubo, en orden y sin repetir."""
    kinds = list(dict.fromkeys(KIND_NAMES[b.kind] for b in blocks))
    name = " + ".join(kinds)
    return name[:1].upper() + name[1:]


def _rows(workout_id: int, blocks: list[ActivityBlockIn]) -> list[ActivityBlock]:
    return [
        ActivityBlock(
            workout_id=workout_id,
            position=n,
            kind=b.kind,
            label=b.label,
            duration_min_s=b.minutes[0] * 60,
            duration_max_s=b.minutes[1] * 60,
            duration_exact=bool(b.duration_exact),
            speed_min_kmh=None if b.speed_kmh is None else b.speed_kmh[0],
            speed_max_kmh=None if b.speed_kmh is None else b.speed_kmh[1],
            distance_km=b.distance_km,
            incline_pct=b.incline_pct,
            intensity=b.intensity,
            in_step_count=b.in_step_count,
            note=b.note,
        )
        for n, b in enumerate(blocks)
    ]


# --- Apuntar -------------------------------------------------------------------------


async def log_session(
    session: AsyncSession,
    user_id: int,
    new: ActivitySessionIn,
    *,
    today: date,
    channel: str,
    source: str | None,
    workout_id: int | None = None,
    confirm_new_session: bool = False,
    mcp_operation_id: int | None = None,
) -> SessionOut:
    """Una sesión con sus bloques. No confirma: quien llama hace el commit, así
    varias sesiones de una misma llamada van todas o ninguna.

    Con `workout_id`, los bloques se unen a ese entreno (el mismo día, del mismo
    usuario y todavía sin bloques: para cambiarlos está corregir). Sin él, si el
    día ya tiene entrenos y no viene `confirm_new_session`, se pregunta.
    """
    check_day(new.day, today)
    await _lock_day(session, user_id, new.day)

    if workout_id is not None:
        workout = await _owned_workout(session, user_id, workout_id)
        if workout.day.date != new.day:
            raise ActivityRefused(
                f"workout {workout_id} is from {workout.day.date.isoformat()}, "
                f"not {new.day.isoformat()}"
            )
        if workout.blocks:
            raise ActivityRefused(
                f"workout {workout_id} already has blocks: correct them with correct_activity"
            )
        status = "attached"
    else:
        if not confirm_new_session:
            existing = await existing_workouts(session, user_id, new.day)
            if existing:
                raise PossibleDuplicate(new.day, existing)
        day = await session.scalar(select(Day).where(Day.user_id == user_id, Day.date == new.day))
        if day is None:
            day = Day(user_id=user_id, date=new.day)
            session.add(day)
            await session.flush()
        workout = Workout(
            day_id=day.id, name=new.name or default_name(new.blocks), source=source
        )
        session.add(workout)
        await session.flush()
        status = "logged"

    rows = _rows(workout.id, new.blocks)
    session.add_all(rows)
    await session.flush()
    session.add(
        ActivityChange(
            user_id=user_id,
            workout_id=workout.id,
            action="create",
            channel=channel,
            mcp_operation_id=mcp_operation_id,
            before=None,
            after=_snapshot(rows),
        )
    )
    return await _session_out(session, workout, status)


# --- Corregir y retirar -----------------------------------------------------------------


async def correct_session(
    session: AsyncSession,
    user_id: int,
    workout_id: int,
    blocks: list[ActivityBlockIn],
    *,
    channel: str,
    mcp_operation_id: int | None = None,
) -> SessionOut:
    """Sustituye los bloques de una sesión tuya. Las series no se tocan."""
    workout = await _owned_workout(session, user_id, workout_id)
    before = _snapshot(workout.blocks)
    for old in list(workout.blocks):
        await session.delete(old)
    await session.flush()
    rows = _rows(workout.id, blocks)
    session.add_all(rows)
    await session.flush()
    session.add(
        ActivityChange(
            user_id=user_id,
            workout_id=workout.id,
            action="correct",
            channel=channel,
            mcp_operation_id=mcp_operation_id,
            before=before,
            after=_snapshot(rows),
        )
    )
    session.expire(workout, ["blocks"])
    return await _session_out(session, workout, "corrected")


async def retire_session(
    session: AsyncSession,
    user_id: int,
    workout_id: int,
    *,
    channel: str,
    mcp_operation_id: int | None = None,
) -> SessionOut:
    """Retira lo contado en resumen. Sin series, la sesión entera (y el día si se
    queda vacío); con series, sólo sus bloques: lo apuntado en la app se queda."""
    workout = await _owned_workout(session, user_id, workout_id)
    if not workout.blocks:
        raise ActivityRefused(f"workout {workout_id} has no activity blocks to take back")
    before = _snapshot(workout.blocks)
    out = await _session_out(session, workout, "retired")
    sets = out.sets
    change = ActivityChange(
        user_id=user_id,
        workout_id=workout.id,
        action="retire",
        channel=channel,
        mcp_operation_id=mcp_operation_id,
        before=before,
        after=None if sets == 0 else "[]",
    )
    session.add(change)
    if sets == 0:
        day_id = workout.day_id
        await session.delete(workout)
        await session.flush()
        remaining = await session.scalar(
            select(func.count()).select_from(Workout).where(Workout.day_id == day_id)
        )
        if remaining == 0:
            await session.delete(await session.get(Day, day_id))
    else:
        for old in list(workout.blocks):
            await session.delete(old)
    await session.flush()
    return out.model_copy(update={"blocks": [], "total_minutes": None})


__all__ = [
    "ACTIVITY_CONTRACT",
    "ActivityRefused",
    "PossibleDuplicate",
    "SessionOut",
    "correct_session",
    "log_session",
    "retire_session",
]
