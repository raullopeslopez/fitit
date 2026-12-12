"""Actividad contra Postgres de verdad (#433).

La suite de siempre corre en SQLite en memoria, que no hace cumplir claves
foráneas, no tiene concurrencia real y crea el esquema con `create_all`. Lo que
sólo se ve en Postgres se prueba aquí: la migración de ida y vuelta, las
restricciones CHECK, `ON DELETE SET NULL` y dos llamadas a la vez.

Corre sólo con `FITIT_PG_URL` (una base **desechable**: se borra su esquema).
CI la pasa contra su servicio de Postgres; en local:

    FITIT_PG_URL=postgresql+asyncpg://fitit@127.0.0.1:55432/fitit_test \\
        uv run python -m pytest tests/pg -p no:xdist
"""

import asyncio
import os
import subprocess
from datetime import date, timedelta
from pathlib import Path

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app import mcp_activity
from app.activity import activity_date
from app.auth import hash_password
from app.energy_read import read_energy
from app.mcp_food import McpRefused
from app.activity_sets import ExerciseSetsIn
from app.models import ActivityBlock, ActivityChange, Day, SetEntry, User, Workout

PG = os.environ.get("FITIT_PG_URL")
pytestmark = pytest.mark.skipif(not PG, reason="needs FITIT_PG_URL (a throwaway Postgres)")

BACKEND = Path(__file__).resolve().parents[2]
BEFORE = "e5b9d3a7c418"


def head() -> str:
    """La cabeza de Alembic, la que sea: la migración de actividad
    (`b3e8f1a2c947`) ya no es la última, y fijarla aquí rompía este test con
    cada migración nueva encima."""
    from alembic.config import Config
    from alembic.script import ScriptDirectory

    return ScriptDirectory.from_config(Config(str(BACKEND / "alembic.ini"))).get_current_head()
TODAY = date(2026, 12, 10)


def alembic(*args):
    subprocess.run(
        ["uv", "run", "alembic", *args],
        cwd=BACKEND,
        env={**os.environ, "DATABASE_URL": PG},
        check=True,
        capture_output=True,
    )


def sql(statement):
    async def go():
        engine = create_async_engine(PG)
        async with engine.begin() as conn:
            result = await conn.execute(text(statement))
            rows = result.all() if result.returns_rows else None
        await engine.dispose()
        return rows

    return asyncio.run(go())


@pytest.fixture(scope="module", autouse=True)
def schema():
    sql("DROP SCHEMA public CASCADE")
    sql("CREATE SCHEMA public")
    alembic("upgrade", "head")
    yield


def run(fn):
    """Una corrutina con su propio motor: cada test, su bucle."""

    async def go():
        engine = create_async_engine(PG)
        try:
            return await fn(async_sessionmaker(engine, expire_on_commit=False))
        finally:
            await engine.dispose()

    return asyncio.run(go())


def new_user(name):
    async def add(sm):
        async with sm() as session:
            user = User(username=name, password_hash=hash_password("x"))
            session.add(user)
            await session.commit()
            return user.id

    return run(add)


def walk(day, **extra):
    return mcp_activity.LogSessionIn(day=day, blocks=[{"kind": "walk", "minutes": 30}], **extra)


# --- Migración ----------------------------------------------------------------------


def test_the_migration_goes_down_and_up_again():
    alembic("downgrade", BEFORE)
    tables = {r[0] for r in sql("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")}
    assert not {"activity_blocks", "activity_changes"} & tables
    columns = {r[0] for r in sql("SELECT column_name FROM information_schema.columns WHERE table_name = 'workouts'")}
    assert "source" not in columns
    columns = {r[0] for r in sql("SELECT column_name FROM information_schema.columns WHERE table_name = 'sets'")}
    assert "source" not in columns
    alembic("upgrade", "head")
    assert sql("SELECT version_num FROM alembic_version") == [(head(),)]


# --- Restricciones -----------------------------------------------------------------


@pytest.mark.parametrize(
    "values",
    [
        "'yoga', 600, 600, NULL, NULL",  # tipo desconocido
        "'walk', 600, 300, NULL, NULL",  # máximo < mínimo
        "'walk', 0, 0, NULL, NULL",  # duración cero
        "'walk', 600, 600, 5, NULL",  # velocidad a medias
    ],
)
def test_the_database_refuses_what_the_contract_refuses(values):
    user = new_user(f"u-{abs(hash(values))}")

    async def go(sm):
        async with sm() as session:
            day = Day(user_id=user, date=TODAY)
            session.add(day)
            await session.flush()
            w = Workout(day_id=day.id)
            session.add(w)
            await session.commit()
            with pytest.raises(IntegrityError):
                await session.execute(
                    text(
                        "INSERT INTO activity_blocks (workout_id, position, kind, duration_min_s, "
                        "duration_max_s, speed_min_kmh, speed_max_kmh, duration_exact) "
                        f"VALUES ({w.id}, 0, {values}, true)"
                    )
                )

    run(go)


def test_deleting_a_workout_keeps_its_trail():
    user = new_user("trail")

    async def go(sm):
        async with sm() as session:
            out = await mcp_activity.log(session, user, "c", "r-trail", [walk(TODAY)], today=TODAY)
        wid = out.sessions[0].workout_id
        async with sm() as session:
            await session.execute(text(f"DELETE FROM workouts WHERE id = {wid}"))
            await session.commit()
        async with sm() as session:
            change = await session.scalar(select(ActivityChange).where(ActivityChange.user_id == user))
            blocks = await session.scalar(select(func.count()).select_from(ActivityBlock))
            return change, blocks

    change, blocks = run(go)
    assert change.action == "create" and change.workout_id is None
    assert blocks == 0


# --- Concurrencia ------------------------------------------------------------------


def _workouts(sm, user):
    async def count():
        async with sm() as session:
            return await session.scalar(
                select(func.count()).select_from(Workout).join(Day).where(Day.user_id == user)
            )

    return count()


def test_two_retries_at_once_log_once():
    user = new_user("retry")

    async def go(sm):
        async def call():
            async with sm() as session:
                return await mcp_activity.log(session, user, "c", "same-id", [walk(TODAY)], today=TODAY)

        results = await asyncio.gather(call(), call())
        return results, await _workouts(sm, user)

    (first, second), workouts = run(go)
    assert first == second
    assert workouts == 1


def test_two_different_sessions_at_once_on_an_empty_day_do_not_both_skip_the_question():
    """Sin serializar, las dos ven el día vacío, ninguna pregunta y quedan dos
    sesiones que nadie confirmó. Una entra; la otra pregunta."""
    user = new_user("race")
    day = TODAY - timedelta(days=1)

    async def go(sm):
        async def call(rid):
            async with sm() as session:
                try:
                    return await mcp_activity.log(session, user, "c", rid, [walk(day)], today=TODAY)
                except McpRefused as refused:
                    return refused

        results = await asyncio.gather(call("a"), call("b"))
        return results, await _workouts(sm, user)

    results, workouts = run(go)
    assert workouts == 1
    assert sum(isinstance(r, McpRefused) for r in results) == 1
    refused = next(r for r in results if isinstance(r, McpRefused))
    assert "already has" in str(refused)


def test_two_calls_adding_sets_to_one_workout_at_once_keep_their_order():
    """Las dos leen el último `set_index` del entreno: sin el bloqueo del día,
    las dos escribirían el mismo y el orden de las series quedaría al azar (#441)."""
    user = new_user("sets-race")
    day = TODAY - timedelta(days=1)
    squat = [ExerciseSetsIn(exercise="Sentadilla", sets=[{"reps": 5, "load": 100, "unit": "kg"}] * 2)]

    async def go(sm):
        async with sm() as session:
            first = await mcp_activity.log_sets_tool(
                session, user, "c", "open", squat, day=day, workout_id=None,
                confirm_new_session=False, name=None, today=TODAY,
            )

        async def call(rid):
            async with sm() as session:
                return await mcp_activity.log_sets_tool(
                    session, user, "c", rid, squat, day=None, workout_id=first.workout_id,
                    confirm_new_session=False, name=None, today=TODAY,
                )

        await asyncio.gather(call("a"), call("b"), call("b"))
        async with sm() as session:
            return list(
                await session.scalars(
                    select(SetEntry.set_index)
                    .where(SetEntry.workout_id == first.workout_id)
                    .order_by(SetEntry.set_index)
                )
            )

    assert run(go) == list(range(6))


# --- Lectura -----------------------------------------------------------------------


def test_energy_reads_the_same_on_postgres():
    user = new_user("energy")

    async def go(sm):
        async with sm() as session:
            await session.execute(
                text(f"INSERT INTO body_weights (user_id, measured_on, kg) VALUES ({user}, '{TODAY}', 80)")
            )
            await session.execute(
                text(f"INSERT INTO daily_steps (user_id, date, steps) VALUES ({user}, '{TODAY - timedelta(days=1)}', 8000)")
            )
            await session.commit()
        async with sm() as session:
            await mcp_activity.log(
                session,
                user,
                "c",
                "e",
                [
                    mcp_activity.LogSessionIn(
                        day=TODAY,
                        blocks=[{"kind": "run", "minutes": 15, "speed_kmh": [6.5, 8.5], "in_step_count": False}],
                    )
                ],
                today=TODAY,
            )
        async with sm() as session:
            return await read_energy(session, user, TODAY - timedelta(days=1), TODAY, today=TODAY)

    yesterday, today = run(go).days
    assert yesterday.weight_kg is None  # la pesada es de hoy: no vale para ayer
    assert today.active_kcal == (130, 170) and today.coverage == "partial"


def test_activity_date_is_madrid():
    from datetime import UTC, datetime

    assert activity_date(datetime(2026, 12, 9, 23, 30, tzinfo=UTC)) == date(2026, 12, 10)


def test_two_take_backs_at_once_retire_once():
    """Dos «quítalo» a la vez (ids distintos): uno retira, el otro se entera de
    que ya no hay nada que quitar. Ninguno revienta."""
    user = new_user("retire-race")

    async def go(sm):
        async with sm() as session:
            out = await mcp_activity.log(session, user, "c", "to-retire", [walk(TODAY)], today=TODAY)
        wid = out.sessions[0].workout_id

        async def retire(rid):
            async with sm() as session:
                try:
                    return await mcp_activity.correct(session, user, "c", rid, wid, None, True)
                except McpRefused as refused:
                    return refused

        results = await asyncio.gather(retire("x"), retire("y"))
        return results, await _workouts(sm, user)

    results, workouts = run(go)
    assert workouts == 0
    assert sum(isinstance(r, McpRefused) for r in results) == 1
