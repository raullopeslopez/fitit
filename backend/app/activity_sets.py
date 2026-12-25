"""Series de fuerza contadas al chat: apuntarlas y corregirlas (#441).

«Hoy press banca: 60x10, 70x8, 80x6» trae lo que falta en un bloque —ejercicio,
carga y repeticiones— y entonces sí son series: van a `sets`, como las del
móvil, y cuentan en historial, marcas y progreso. Lo que no se dijo no se
inventa: sin carga dicha, la serie no lleva peso (`NULL`, no 0); una carga sin
su unidad se rechaza en vez de suponer kilos.

Garantías, las mismas que los bloques (`activity_log.py`):

- **Ejercicios sin duplicados.** Se resuelve contra los tuyos
  (`find_exercise`: mayúsculas, acentos y espacios no cuentan). Si no hay uno
  igual pero sí parecidos, se pregunta con sus ids; sólo se crea uno nuevo si
  nadie se le parece o si el usuario dijo que es nuevo (`new_exercise`).
- **No se fusiona por parecido.** Unirse a un entreno es por su `workout_id`;
  un día con entrenos y sin él, se pregunta (`PossibleDuplicate`).
- **Lo de la app no se toca.** Se añaden series; `correct_sets` sólo corrige o
  quita las que apuntó el chat (`source = 'chat'`).
- **El tiempo no se cuenta dos veces.** Una serie del chat no cronometra la
  sesión (`session_length.timing_moments`): si tenía bloques, mandan ellos; si
  la medían sus series de la app, la siguen midiendo esas.
- Todo en una transacción: quien llama hace el commit. Rastro en
  `activity_changes` (`add_sets`, `correct_sets`).
"""

from __future__ import annotations

import difflib
import json
from datetime import UTC, date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from .activity_log import (
    ActivityRefused,
    PossibleDuplicate,
    _lock_day,
    _owned_workout,
    check_day,
    existing_workouts,
)
from .exercise_repo import find_exercise, get_or_create_exercise
from .models import ActivityChange, Day, Exercise, SetEntry, Workout
from .naming import fold_exercise_name

SOURCE = "chat"
LB_TO_KG = 0.45359237
MAX_LOAD_KG = 1000.0
# Para decir «parecido»: el nombre de uno contiene las palabras del otro, o se
# escriben casi igual (una errata). Las palabras de relleno no cuentan.
SIMILARITY = 0.8
FILLER = frozenset({"de", "del", "con", "la", "el", "en", "a", "al", "y"})


# --- El contrato -------------------------------------------------------------------


class SetIn(BaseModel):
    """Una serie, como se dijo: repeticiones y, si se dijo, la carga con su unidad."""

    model_config = ConfigDict(extra="forbid")

    reps: int = Field(ge=1, le=1000, description="Repetitions done.")
    load: float | None = Field(
        default=None,
        ge=0,
        description="The load as said, in `unit`. Omit when none was said "
        "(dominadas, fondos): it is not 0.",
    )
    unit: Literal["kg", "lb"] | None = Field(
        default=None, description="kg or lb, as the user said it. Required with a load."
    )
    rpe: float | None = Field(default=None, ge=1, le=10, description="Only if said.")
    note: str | None = Field(default=None, max_length=280)

    @model_validator(mode="after")
    def _unit(self):
        if self.load is not None and self.unit is None:
            raise ValueError("a load needs its unit (kg or lb): ask the user, never assume")
        if self.load is None and self.unit is not None:
            raise ValueError("a unit without a load")
        if self.weight_kg() is not None and self.weight_kg() > MAX_LOAD_KG:
            raise ValueError(f"a load goes up to {MAX_LOAD_KG:g} kg")
        return self

    def weight_kg(self) -> float | None:
        if self.load is None:
            return None
        return self.load if self.unit == "kg" else round(self.load * LB_TO_KG, 2)


class ExerciseSetsIn(BaseModel):
    """Las series de un ejercicio, en el orden en que se hicieron."""

    model_config = ConfigDict(extra="forbid")

    exercise: str | None = Field(
        default=None, max_length=120, description="The exercise as the user said it."
    )
    exercise_id: int | None = Field(
        default=None, description="Instead of the name: the id Fitit gave when it asked which."
    )
    new_exercise: bool = Field(
        default=False,
        description="Only when Fitit listed similar exercises and the user says it is "
        "a different one: create it with this name.",
    )
    sets: list[SetIn] = Field(min_length=1, max_length=30)

    @model_validator(mode="after")
    def _one_way(self):
        if (self.exercise is None) == (self.exercise_id is None):
            raise ValueError("give the exercise name or its exercise_id, one of the two")
        if self.new_exercise and self.exercise is None:
            raise ValueError("new_exercise needs the exercise name")
        return self


class SetOut(BaseModel):
    set_id: int
    exercise_id: int
    exercise: str
    set_index: int
    reps: int | None
    weight_kg: float | None
    rpe: float | None
    note: str | None
    # 'chat', 'typed' (escrita o dictada en la app) o null (no consta).
    source: str | None


class SetsResult(BaseModel):
    workout_id: int
    day: date
    name: str | None
    # logged (sesión nueva) · added (a una que ya estaba) · corrected
    status: str
    # Lo que esta llamada añadió o dejó corregido.
    sets: list[SetOut]
    removed_set_ids: list[int] = []
    # Ejercicios que se dieron de alta en esta llamada.
    created_exercises: list[str] = []
    # Series de la sesión después de la llamada, de la app y del chat.
    total_sets: int


class ExerciseUnclear(ActivityRefused):
    """Hay ejercicios parecidos y ninguno igual: se pregunta."""


class CorrectionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    set_id: int
    remove: bool = Field(default=False, description="true to take this set back.")
    set: SetIn | None = Field(
        default=None, description="The set as it should be. Not with remove."
    )

    @model_validator(mode="after")
    def _one(self):
        if self.remove == (self.set is not None):
            raise ValueError("give the corrected set or remove: true, one of the two")
        return self


# --- Ejercicios ------------------------------------------------------------------------


def _words(name: str) -> frozenset[str]:
    return frozenset(w for w in fold_exercise_name(name).split() if w not in FILLER)


def similar(name: str, candidates: list[Exercise]) -> list[Exercise]:
    """Los ejercicios que podrían ser `name` sin serlo exactamente."""
    target = _words(name)
    key = " ".join(sorted(target))
    out = []
    for e in candidates:
        words = _words(e.name)
        if not words or not target:
            continue
        if target <= words or words <= target or (
            difflib.SequenceMatcher(None, key, " ".join(sorted(words))).ratio() >= SIMILARITY
        ):
            out.append(e)
    return out


async def _pick(
    session: AsyncSession, user_id: int, g: ExerciseSetsIn, mine: list[Exercise]
) -> tuple[Exercise | None, str | None]:
    """El ejercicio de un grupo; o ninguno (se creará), o la duda que preguntar."""
    if g.exercise_id is not None:
        exercise = next((e for e in mine if e.id == g.exercise_id), None)
        if exercise is None:
            raise ActivityRefused(f"exercise {g.exercise_id} was not found")
        return exercise, None
    exercise = await find_exercise(session, user_id, g.exercise)
    if exercise is not None or g.new_exercise:
        return exercise, None
    close = similar(g.exercise, mine)
    if not close:
        return None, None
    listed = ", ".join(f'exercise_id {e.id} "{e.name}"' for e in close)
    return None, f'"{g.exercise}" is unclear between {listed}'


async def _resolve(
    session: AsyncSession, user_id: int, groups: list[ExerciseSetsIn]
) -> tuple[list[Exercise], list[str]]:
    """El ejercicio de cada grupo, creando sólo lo que nadie se parece. Si algo
    no es de fuerza o no está claro, nada: se rechaza la llamada entera."""
    mine = list(
        await session.scalars(select(Exercise).where(Exercise.user_id == user_id).order_by(Exercise.id))
    )
    picked = [await _pick(session, user_id, g, mine) for g in groups]
    resolved = [e for e, _ in picked]
    unclear = [doubt for _, doubt in picked if doubt]
    not_strength = [e.name for e in resolved if e is not None and e.kind != "strength"]
    if not_strength:
        names = ", ".join(f'"{n}"' for n in not_strength)
        raise ActivityRefused(
            f"{names} is not a strength exercise: log it as an activity block with log_activity"
        )
    if unclear:
        raise ExerciseUnclear(
            "; ".join(unclear)
            + ". Ask the user which one; log again with its exercise_id, or with "
            "new_exercise: true if it is a different exercise."
        )
    created: list[str] = []
    out = []
    for g, exercise in zip(groups, resolved):
        if exercise is None:
            exercise = await get_or_create_exercise(session, user_id, g.exercise, kind="strength")
            if exercise.name not in created:
                created.append(exercise.name)
            mine.append(exercise)
        out.append(exercise)
    return out, created


# --- Salida y rastro ---------------------------------------------------------------------


def set_out(entry: SetEntry, exercise: Exercise) -> SetOut:
    return SetOut(
        set_id=entry.id,
        exercise_id=exercise.id,
        exercise=exercise.name,
        set_index=entry.set_index,
        reps=entry.reps,
        weight_kg=entry.weight,
        rpe=entry.rpe,
        note=entry.note,
        source=entry.source,
    )


def _snapshot(pairs: list[tuple[SetEntry, Exercise]]) -> str:
    return json.dumps(
        [set_out(s, e).model_dump() for s, e in pairs], ensure_ascii=False
    )


async def _total(session: AsyncSession, workout_id: int) -> int:
    return await session.scalar(
        select(func.count()).select_from(SetEntry).where(SetEntry.workout_id == workout_id)
    ) or 0


# --- Apuntar -----------------------------------------------------------------------------


async def log_sets(
    session: AsyncSession,
    user_id: int,
    groups: list[ExerciseSetsIn],
    *,
    today: date,
    day: date | None,
    workout_id: int | None,
    confirm_new_session: bool,
    name: str | None,
    channel: str,
    mcp_operation_id: int | None = None,
) -> SetsResult:
    """Añade las series a un entreno tuyo, o a uno nuevo del día. No confirma."""
    if workout_id is not None:
        workout = await _owned_workout(session, user_id, workout_id)
        if day is not None and workout.day.date != day:
            raise ActivityRefused(
                f"workout {workout_id} is from {workout.day.date.isoformat()}, not {day.isoformat()}"
            )
        check_day(workout.day.date, today)
        status = "added"
    else:
        if day is None:
            raise ActivityRefused("give the day, or the workout_id of the session")
        check_day(day, today)
        await _lock_day(session, user_id, day)
        if not confirm_new_session:
            existing = await existing_workouts(session, user_id, day)
            if existing:
                raise PossibleDuplicate(day, existing)
        workout = None
        status = "logged"

    exercises, created = await _resolve(session, user_id, groups)

    if workout is None:
        found = await session.scalar(select(Day).where(Day.user_id == user_id, Day.date == day))
        if found is None:
            found = Day(user_id=user_id, date=day)
            session.add(found)
            await session.flush()
        default = " + ".join(dict.fromkeys(e.name for e in exercises))
        workout = Workout(day_id=found.id, name=(name or default)[:80], source=SOURCE)
        session.add(workout)
        await session.flush()

    last = await session.scalar(
        select(func.max(SetEntry.set_index)).where(SetEntry.workout_id == workout.id)
    )
    index = -1 if last is None else last
    now = datetime.now(UTC)
    added: list[tuple[SetEntry, Exercise]] = []
    for g, exercise in zip(groups, exercises):
        for s in g.sets:
            index += 1
            entry = SetEntry(
                workout_id=workout.id,
                exercise_id=exercise.id,
                set_index=index,
                reps=s.reps,
                weight=s.weight_kg(),
                rpe=s.rpe,
                note=s.note or None,
                created_at=now,
                source=SOURCE,
            )
            session.add(entry)
            added.append((entry, exercise))
    await session.flush()
    session.add(
        ActivityChange(
            user_id=user_id,
            workout_id=workout.id,
            action="add_sets",
            channel=channel,
            mcp_operation_id=mcp_operation_id,
            before=None,
            after=_snapshot(added),
        )
    )
    await session.flush()
    session.expire(workout, ["sets"])
    return SetsResult(
        workout_id=workout.id,
        day=(await session.get(Day, workout.day_id)).date,
        name=workout.name,
        status=status,
        sets=[set_out(s, e) for s, e in added],
        created_exercises=created,
        total_sets=await _total(session, workout.id),
    )


# --- Corregir ------------------------------------------------------------------------------


async def correct_sets(
    session: AsyncSession,
    user_id: int,
    workout_id: int,
    corrections: list[CorrectionIn],
    *,
    channel: str,
    mcp_operation_id: int | None = None,
) -> SetsResult:
    """Corrige o quita series que apuntó el chat. Las de la app no se tocan.

    Si una sesión que abrió el chat se queda sin series ni bloques, se va con su
    día si éste se queda vacío: no queda una sesión fantasma.
    """
    workout = await _owned_workout(session, user_id, workout_id)
    ids = [c.set_id for c in corrections]
    if len(set(ids)) != len(ids):
        raise ActivityRefused("each set once per call")
    rows = {
        s.id: s
        for s in await session.scalars(
            select(SetEntry)
            .where(SetEntry.workout_id == workout.id, SetEntry.id.in_(ids))
            .options(selectinload(SetEntry.exercise))
        )
    }
    missing = [i for i in ids if i not in rows]
    if missing:
        raise ActivityRefused(f"sets {missing} are not in workout {workout_id}")
    foreign = [i for i in ids if rows[i].source != SOURCE]
    if foreign:
        raise ActivityRefused(
            f"sets {foreign} were not logged by the chat: they are corrected in the app"
        )
    before = _snapshot([(rows[i], rows[i].exercise) for i in ids])
    kept: list[tuple[SetEntry, Exercise]] = []
    removed: list[int] = []
    for c in corrections:
        entry = rows[c.set_id]
        if c.remove:
            await session.delete(entry)
            removed.append(entry.id)
            continue
        entry.reps = c.set.reps
        entry.weight = c.set.weight_kg()
        entry.rpe = c.set.rpe
        entry.note = c.set.note or None
        kept.append((entry, entry.exercise))
    await session.flush()
    session.add(
        ActivityChange(
            user_id=user_id,
            workout_id=workout.id,
            action="correct_sets",
            channel=channel,
            mcp_operation_id=mcp_operation_id,
            before=before,
            after=_snapshot(kept),
        )
    )
    total = await _total(session, workout.id)
    day = workout.day.date
    result = SetsResult(
        workout_id=workout.id,
        day=day,
        name=workout.name,
        status="corrected",
        sets=[set_out(s, e) for s, e in kept],
        removed_set_ids=removed,
        total_sets=total,
    )
    if total == 0 and not workout.blocks and workout.source == SOURCE:
        day_id = workout.day_id
        await session.delete(workout)
        await session.flush()
        left = await session.scalar(
            select(func.count()).select_from(Workout).where(Workout.day_id == day_id)
        )
        if left == 0:
            await session.delete(await session.get(Day, day_id))
    await session.flush()
    return result


__all__ = [
    "CorrectionIn",
    "ExerciseSetsIn",
    "SetIn",
    "SetOut",
    "SetsResult",
    "correct_sets",
    "log_sets",
]
