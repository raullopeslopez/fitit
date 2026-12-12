"""p50/p95 de las llamadas de actividad contra un Postgres desechable (#433).

Siembra un usuario sintético con 30 días de sesiones, pasos y pesadas, y mide
`log_activity`, `get_activity`, el gasto activo y el balance de 31 días tal como
los llaman las herramientas (sin la capa HTTP ni el token). **Borra el esquema**:
nunca contra una base con datos reales.

    uv run python -m scripts.bench_activity --database-url postgresql+asyncpg://...
"""

import argparse
import asyncio
import statistics
import subprocess
import time
from datetime import date, datetime, time as wall_time, timedelta
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app import mcp_activity, mcp_food
from app.activity import ACTIVITY_TIMEZONE
from app.activity_read import read_activity
from app.auth import hash_password
from app.energy_read import read_energy
from app.models import BodyWeight, DailySteps, User

TODAY = date(2026, 12, 10)
AS_OF = datetime.combine(TODAY, wall_time(12), tzinfo=ACTIVITY_TIMEZONE)
BACKEND = Path(__file__).resolve().parents[1]


def pct(samples, p):
    ordered = sorted(samples)
    return ordered[min(len(ordered) - 1, round(p / 100 * (len(ordered) - 1)))]


async def timed(n, fn):
    samples = []
    for i in range(n):
        start = time.perf_counter()
        await fn(i)
        samples.append((time.perf_counter() - start) * 1000)
    return samples


async def main(url, n):
    engine = create_async_engine(url)
    async with engine.begin() as conn:
        await conn.execute(text("DROP SCHEMA public CASCADE"))
        await conn.execute(text("CREATE SCHEMA public"))
    subprocess.run(
        ["uv", "run", "alembic", "upgrade", "head"],
        cwd=BACKEND,
        env={"DATABASE_URL": url, "PATH": __import__("os").environ["PATH"]},
        check=True,
        capture_output=True,
    )
    sm = async_sessionmaker(engine, expire_on_commit=False)
    async with sm() as session:
        user = User(username="bench", password_hash=hash_password("x"))
        session.add(user)
        await session.flush()
        for d in range(31):
            day = TODAY - timedelta(days=d)
            session.add(DailySteps(user_id=user.id, date=day, steps=6000 + 100 * d))
            if d % 7 == 0:
                session.add(BodyWeight(user_id=user.id, measured_on=day, kg=80.0))
        await session.commit()
        uid = user.id

    blocks = [
        {"kind": "strength", "minutes": 15},
        {"kind": "walk", "minutes": 15, "speed_kmh": [5, 5.5]},
        {"kind": "run", "minutes": 15, "speed_kmh": [6.5, 8.5]},
    ]

    async def log(i):
        day = TODAY - timedelta(days=i % 30)
        async with sm() as session:
            await mcp_activity.log(
                session,
                uid,
                "bench",
                f"r{i}",
                [mcp_activity.LogSessionIn(day=day, blocks=blocks, confirm_new_session=True)],
                today=TODAY,
            )

    async def activity(_):
        async with sm() as session:
            await read_activity(session, uid, TODAY - timedelta(days=30), TODAY, today=TODAY)

    async def energy(_):
        async with sm() as session:
            await read_energy(session, uid, TODAY - timedelta(days=30), TODAY, today=TODAY)

    async def balance(_):
        async with sm() as session:
            read = await mcp_food.read_days(session, uid, TODAY - timedelta(days=30), TODAY, TODAY)
            await mcp_food.with_energy(session, uid, read.days, as_of=AS_OF)

    results = {
        "log_activity (1 sesión, 3 bloques)": await timed(n, log),
        "get_activity (31 días)": await timed(n, activity),
        "gasto activo (31 días)": await timed(n, energy),
        "get_days + energy (31 días)": await timed(max(5, n // 5), balance),
    }
    await engine.dispose()
    print(f"{'llamada':40} {'n':>4} {'p50 ms':>8} {'p95 ms':>8}")
    for name, samples in results.items():
        print(f"{name:40} {len(samples):>4} {statistics.median(samples):>8.1f} {pct(samples, 95):>8.1f}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database-url", required=True)
    parser.add_argument("-n", type=int, default=50)
    args = parser.parse_args()
    asyncio.run(main(args.database_url, args.n))
