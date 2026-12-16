"""El benchmark del descubrimiento (#426): dónde se niega a sembrar, y que en un
SQLite desechable mide de verdad, sin red y sin dejar nada detrás."""

import asyncio
from datetime import UTC, datetime

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.auth import hash_password
from app.models import Base, Food, LogEntry, User
from scripts.bench_discovery import Refused, bench, check_target, main, normalize


@pytest.mark.parametrize(
    "url",
    [
        "postgresql://u:p@ep-prod.eu-central-1.aws.neon.tech/neondb?sslmode=require",
        "postgresql://u:p@ep-prod.neon.tech/fitit",
        "postgresql://u:p@dpg-abc.frankfurt-postgres.render.com/fitit_dev",
    ],
)
def test_refuses_what_does_not_look_disposable(url):
    with pytest.raises(Refused):
        check_target(normalize(url))


@pytest.mark.parametrize(
    "url",
    [
        "postgresql://u:p@ep-dev.us-east-2.aws.neon.tech/fitit_dev?sslmode=require",
        "postgresql+asyncpg://u:p@localhost/fitit_bench",
        "sqlite+aiosqlite:///bench.db",
    ],
)
def test_accepts_disposable_targets(url):
    check_target(normalize(url))


def _db(tmp_path, *, with_diary_user):
    url = "sqlite+aiosqlite:///" + (tmp_path / "b.db").as_posix()

    async def go():
        engine = create_async_engine(url)
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        if with_diary_user:
            async with async_sessionmaker(engine)() as s:
                user = User(username="alguien", password_hash=hash_password("x"))
                s.add(user)
                await s.flush()
                food = Food(name="Pan", name_folded="pan", kcal_100g=250)
                s.add(food)
                await s.flush()
                now = datetime.now(UTC)
                s.add(
                    LogEntry(
                        user_id=user.id,
                        logged_at=now,
                        log_date=now.date(),
                        food_id=food.id,
                        food_name_snapshot="Pan",
                        grams=50,
                    )
                )
                await s.commit()
        await engine.dispose()

    asyncio.run(go())
    return url


def _count(url):
    async def go():
        engine = create_async_engine(url)
        async with async_sessionmaker(engine)() as s:
            out = (
                await s.scalar(select(func.count(User.id))),
                await s.scalar(select(func.count(Food.id))),
            )
        await engine.dispose()
        return out

    return asyncio.run(go())


def test_refuses_a_database_with_someone_s_diary(tmp_path):
    url = _db(tmp_path, with_diary_user=True)
    with pytest.raises(Refused, match="--accept-user"):
        asyncio.run(bench(url, n=1, warmup=0, ciqual=10, off=10))
    assert _count(url) == (1, 1)  # no sembró nada


def test_measures_every_mode_without_network_and_cleans_up(tmp_path):
    url = _db(tmp_path, with_diary_user=False)
    rows, meta = asyncio.run(bench(url, n=2, warmup=1, ciqual=150, off=150))
    names = [r.name for r in rows]
    for mode in ("habitual", "hibrido", "descubrimiento"):
        assert f"discover {mode} k=10" in names and f"alternatives {mode} k=6" in names
    assert all(r.web == 0 for r in rows)
    assert all(len(r.ms) == 2 and r.sql > 0 for r in rows)
    assert all(r.bytes > 0 for r in rows if not r.name.startswith("search_foods"))
    assert meta["shared_foods"] == 300
    assert _count(url) == (0, 0)


def test_the_default_is_a_throwaway_sqlite(capsys):
    assert main(["-n", "1", "--warmup", "0", "--ciqual", "40", "--off", "40"]) == 0
    out = capsys.readouterr().out
    assert "sqlite" in out and "no representa Postgres" in out
