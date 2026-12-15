"""El motor de candidatos contra Postgres de verdad (#421).

SQLite y Postgres no comparan igual en todo: `NULL` en `NOT IN`, la división
de flotantes, `sum(CASE…)` sobre ninguna fila. Aquí se comprueba que en
Postgres salen los mismos candidatos que dicen los escenarios, y que el plan
no necesita índices nuevos con un catálogo del tamaño del de producción.

Corre sólo con `FITIT_PG_URL` (una base **desechable**: se borra su esquema).
"""

import asyncio
import os
import subprocess
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.auth import hash_password
from app.food_discovery import DiscoverIn, discover
from app.models import Food, LogEntry, User
from app.naming import fold_exercise_name as fold

PG = os.environ.get("FITIT_PG_URL")
pytestmark = pytest.mark.skipif(not PG, reason="needs FITIT_PG_URL (a throwaway Postgres)")

BACKEND = Path(__file__).resolve().parents[2]
TODAY = date(2026, 12, 13)


def _sql(statement):
    async def go():
        engine = create_async_engine(PG)
        async with engine.begin() as conn:
            await conn.execute(text(statement))
        await engine.dispose()

    asyncio.run(go())


def run(fn):
    async def go():
        engine = create_async_engine(PG)
        try:
            return await fn(async_sessionmaker(engine, expire_on_commit=False))
        finally:
            await engine.dispose()

    return asyncio.run(go())


def _food(name, *, kcal, protein, subgroup=None, brand=None, user_id=None):
    return Food(
        user_id=user_id,
        name=name,
        name_folded=fold(name),
        brand=brand,
        brand_folded=fold(brand) if brand else None,
        source="off" if brand else ("ciqual" if user_id is None else "manual"),
        kcal_100g=kcal,
        protein_100g=protein,
        subgroup_code=subgroup,
    )


@pytest.fixture(scope="module")
def world():
    _sql("DROP SCHEMA public CASCADE")
    _sql("CREATE SCHEMA public")
    subprocess.run(
        ["uv", "run", "alembic", "upgrade", "head"],
        cwd=BACKEND,
        env={**os.environ, "DATABASE_URL": PG},
        check=True,
        capture_output=True,
    )

    async def seed(sm):
        async with sm() as s:
            me, other = User(username="yo", password_hash=hash_password("x")), User(
                username="otro", password_hash=hash_password("x")
            )
            s.add_all([me, other])
            await s.flush()
            pavo = _food("Pechuga de pavo", kcal=105, protein=21, subgroup="0402")
            s.add_all(
                [
                    pavo,
                    _food("Skyr natural", kcal=63, protein=11, brand="Hacendado"),
                    _food("Yogur griego", kcal=120, protein=4, subgroup="0502"),
                    _food("Barrita misteriosa", kcal=200, protein=None),
                    _food("Batido secreto", kcal=60, protein=12, user_id=other.id),
                ]
            )
            # Volumen: el catálogo de producción tiene ~11.000 filas.
            s.add_all(
                _food(f"Relleno {i}", kcal=300, protein=2, brand="Marca" if i % 3 else None)
                for i in range(11000)
            )
            await s.flush()
            s.add(
                LogEntry(
                    user_id=me.id,
                    logged_at=datetime(2026, 12, 10, 12, tzinfo=UTC),
                    log_date=TODAY - timedelta(days=3),
                    food_id=pavo.id,
                    food_name_snapshot=pavo.name,
                    grams=100,
                )
            )
            await s.commit()
            return me.id

    uid = run(seed)
    _sql("ANALYZE")
    return uid


def ask(uid, **criteria):
    async def go(sm):
        async with sm() as s:
            return await discover(s, uid, DiscoverIn(**criteria), today=TODAY)

    return run(go)


def names(out):
    return {c.name for c in out.candidates}


def test_filters_nulls_and_isolation(world):
    out = ask(world, per_100g={"protein": {"min": 10}})
    assert names(out) == {"Pechuga de pavo", "Skyr natural"}
    assert out.excluded_unknown == {"protein": 1}


def test_discovery_leaves_out_what_i_ate(world):
    # `NOT IN` con una lista sin nulos: en Postgres `NOT IN (…, NULL)` no deja pasar nada.
    out = ask(world, mode="descubrimiento", per_100g={"protein": {"min": 10}})
    assert names(out) == {"Skyr natural"}


def test_habitual_and_density(world):
    out = ask(world, mode="habitual", protein_per_100kcal_min=15)
    assert names(out) == {"Pechuga de pavo"}
    assert out.candidates[0].times_eaten == 1


def test_restriction_by_family_and_name(world):
    out = ask(world, exclude=["lactosa"], per_100g={"protein": {"min": 4}})
    assert names(out) == {"Pechuga de pavo"}


def test_plan_needs_no_new_index(world):
    """`EXPLAIN ANALYZE` antes de añadir un índice (AC de #421): con 11.000
    filas la consulta de candidatos se resuelve en milisegundos sin índice."""

    async def go(sm):
        async with sm() as s:
            plan = (
                await s.execute(
                    text(
                        "EXPLAIN (ANALYZE, FORMAT JSON) SELECT id FROM foods "
                        "WHERE archived IS false AND (user_id IS NULL OR user_id = :u) "
                        "AND protein_100g IS NOT NULL AND protein_100g >= 10 "
                        "ORDER BY user_id IS NULL, length(name_folded), name_folded, id LIMIT 300"
                    ),
                    {"u": world},
                )
            ).scalar_one()
        return plan[0]["Execution Time"]

    assert run(go) < 100
