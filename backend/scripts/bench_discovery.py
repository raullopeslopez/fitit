"""Baseline del descubrimiento de alimentos contra un Postgres desechable (#420).

Siembra un catálogo con la forma del de producción (medido el 2026-12-13:
3.185 CIQUAL con grupo, 7.865 Open Food Facts sin grupo, el 64 % sin fibra) y un
usuario con 31 días de diario (220 entradas, ~107 alimentos distintos), más otro
usuario con alimentos propios que no deben aparecer. Mide:

- `search_foods` tal como está hoy, de referencia;
- el **motor** de #421 (`app/food_discovery.discover`), en sus tres modos;
- el **prototipo** de #420 con el que se fijó la baseline (filtrar en SQL antes de
  ordenar, excluir lo comido hace poco, top-k), en sus tres modos;
- el tamaño de una respuesta compacta con k = 10 y k = 30.

El prototipo se queda para comparar con la baseline de #420. **Borra el esquema**: nunca contra una base con
datos reales.

    uv run python -m scripts.bench_discovery --database-url postgresql+asyncpg://...
"""

import argparse
import asyncio
import json
import os
import random
import statistics
import subprocess
import time
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

from sqlalchemy import and_, select, text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app import food_search
from app.auth import hash_password
from app.food_discovery import DiscoverIn, discover
from app.models import Food, LogEntry, User, visible_foods
from app.naming import fold_exercise_name as fold

TODAY = date(2026, 12, 13)
BACKEND = Path(__file__).resolve().parents[1]
SUBGRUPOS = ["0101", "0204", "0301", "0401", "0404", "0411", "0501", "0601", "0701", "0801"]
MARCAS = ["Hacendado", "Eroski", "Carrefour", "Dia", "Lidl", "Danone", "Pascual", "Alpro"]
PALABRAS = ["pollo", "yogur", "queso", "pan", "leche", "atún", "arroz", "huevo", "pavo", "skyr"]


def pct(samples, p):
    ordered = sorted(samples)
    return ordered[min(len(ordered) - 1, round(p / 100 * (len(ordered) - 1)))]


async def timed(n, fn):
    samples, out = [], None
    for i in range(n):
        start = time.perf_counter()
        out = await fn(i)
        samples.append((time.perf_counter() - start) * 1000)
    return samples, out


def _food(rng, i, *, source, user_id=None):
    kcal = rng.uniform(20, 600)
    protein = rng.uniform(0, 35)
    name = f"{rng.choice(PALABRAS)} {source} {i}"
    off = source == "off"
    return Food(
        user_id=user_id,
        name=name,
        name_folded=fold(name),
        brand=rng.choice(MARCAS) if off or user_id else None,
        brand_folded=fold(rng.choice(MARCAS)) if off or user_id else None,
        barcode=f"84{i:011d}" if off else None,
        source=source,
        source_ref=f"{source}-{i}" if user_id is None else None,
        # Los nulos con la proporción de producción: el catálogo comercial no
        # tiene grupo, y un 0,7 % sin proteína; CIQUAL, un 3 % sin kcal.
        kcal_100g=None if (source == "ciqual" and rng.random() < 0.03) else kcal,
        protein_100g=None if rng.random() < 0.007 else protein,
        fat_100g=rng.uniform(0, 30),
        carbs_100g=rng.uniform(0, 70),
        fiber_100g=None if (off and rng.random() < 0.64) else rng.uniform(0, 8),
        group_code=None if off or user_id else "0" + str(rng.randint(1, 9)),
        subgroup_code=None if off or user_id else rng.choice(SUBGRUPOS),
        package_grams=rng.choice([125, 250, 500, None]) if off else None,
    )


async def seed(sm, rng):
    async with sm() as session:
        me = User(username="bench", password_hash=hash_password("x"))
        other = User(username="otro", password_hash=hash_password("x"))
        session.add_all([me, other])
        await session.flush()
        catalogue = [_food(rng, i, source="ciqual") for i in range(3185)]
        catalogue += [_food(rng, i, source="off") for i in range(7865)]
        mine = [_food(rng, i, source="manual", user_id=me.id) for i in range(25)]
        theirs = [_food(rng, i, source="manual", user_id=other.id) for i in range(25)]
        session.add_all(catalogue + mine + theirs)
        await session.flush()
        eaten = rng.sample(catalogue, 82) + mine
        for n in range(220):
            day = TODAY - timedelta(days=n % 31)
            f = rng.choice(eaten)
            session.add(
                LogEntry(
                    user_id=me.id,
                    logged_at=datetime.combine(day, datetime.min.time(), tzinfo=UTC),
                    log_date=day,
                    meal_slot=rng.choice(["desayuno", "comida", "cena", "snack"]),
                    food_id=f.id,
                    food_name_snapshot=f.name,
                    grams=150,
                    kcal=f.kcal_100g,
                    protein=f.protein_100g,
                )
            )
        await session.commit()
        return me.id


def candidates_stmt(user_id, *, mode, min_protein_per_100kcal, k, recent_days=3):
    """Prototipo: filtra en SQL y ordena por densidad proteica, top-k.

    `habitual` sólo lo que has comido en 28 días; `descubrimiento` sólo lo que
    no; `hibrido` todo. Lo de los últimos `recent_days` días queda fuera.
    Un nulo en kcal o proteína no entra: no se puede comprobar el filtro.
    """
    eaten_28 = select(LogEntry.food_id).where(
        LogEntry.user_id == user_id, LogEntry.log_date >= TODAY - timedelta(days=28)
    )
    eaten_recent = select(LogEntry.food_id).where(
        LogEntry.user_id == user_id, LogEntry.log_date >= TODAY - timedelta(days=recent_days)
    )
    density = Food.protein_100g * 100 / Food.kcal_100g
    where = and_(
        visible_foods(user_id),
        Food.kcal_100g > 0,
        Food.protein_100g.is_not(None),
        density >= min_protein_per_100kcal,
        Food.id.not_in(eaten_recent),
    )
    if mode == "habitual":
        where = and_(where, Food.id.in_(eaten_28))
    elif mode == "descubrimiento":
        where = and_(where, Food.id.not_in(eaten_28))
    return (
        select(
            Food.id,
            Food.name,
            Food.brand,
            Food.kcal_100g,
            Food.protein_100g,
            Food.fat_100g,
            Food.carbs_100g,
            Food.subgroup_code,
            Food.source,
            Food.package_grams,
        )
        .where(where)
        .order_by(density.desc(), Food.id)
        .limit(k)
    )


def compact(row):
    return {
        "food_id": row.id,
        "name": row.name,
        "brand": row.brand,
        "per_100g": {
            "kcal": row.kcal_100g,
            "protein": row.protein_100g,
            "fat": row.fat_100g,
            "carbs": row.carbs_100g,
        },
        "family": row.subgroup_code,
        "source": row.source,
        "package_g": row.package_grams,
    }


async def main(url, n):
    engine = create_async_engine(url)
    async with engine.begin() as conn:
        await conn.execute(text("DROP SCHEMA public CASCADE"))
        await conn.execute(text("CREATE SCHEMA public"))
    subprocess.run(
        ["uv", "run", "alembic", "upgrade", "head"],
        cwd=BACKEND,
        env={"DATABASE_URL": url, "PATH": os.environ["PATH"]},
        check=True,
        capture_output=True,
    )
    sm = async_sessionmaker(engine, expire_on_commit=False)
    uid = await seed(sm, random.Random(420))
    async with engine.begin() as conn:
        await conn.execute(text("ANALYZE"))

    async def search(i):
        async with sm() as session:
            return await food_search.search(session, uid, PALABRAS[i % len(PALABRAS)])

    def candidates(mode, k):
        async def run(_):
            async with sm() as session:
                stmt = candidates_stmt(uid, mode=mode, min_protein_per_100kcal=8, k=k)
                return (await session.execute(stmt)).all()

        return run

    def engine_run(mode, k):
        q = DiscoverIn(mode=mode, protein_per_100kcal_min=8, k=k)

        async def run(_):
            async with sm() as session:
                return await discover(session, uid, q, today=TODAY)

        return run

    results = {"search_foods (palabra suelta)": await timed(n, search)}
    for mode in ("habitual", "hibrido", "descubrimiento"):
        for k in (10, 30):
            results[f"prototipo {mode} k={k}"] = await timed(n, candidates(mode, k))
    for mode in ("habitual", "hibrido", "descubrimiento"):
        for k in (10, 30):
            results[f"motor {mode} k={k}"] = await timed(n, engine_run(mode, k))

    async with sm() as session:
        stmt = candidates_stmt(uid, mode="hibrido", min_protein_per_100kcal=8, k=10)
        plan = (
            (
                await session.execute(
                    text(
                        "EXPLAIN ANALYZE "
                        + str(
                            stmt.compile(
                                dialect=engine.dialect, compile_kwargs={"literal_binds": True}
                            )
                        )
                    )
                )
            )
            .scalars()
            .all()
        )
    await engine.dispose()

    report(results, plan)


def report(results, plan):
    print(f"{'llamada':36} {'n':>4} {'p50 ms':>8} {'p95 ms':>8} {'filas':>6} {'bytes':>7}")
    for name, (samples, out) in results.items():
        if name.startswith("motor"):
            size, out = len(out.model_dump_json()), out.candidates
        elif name.startswith("prototipo"):
            size = len(json.dumps([compact(r) for r in out], ensure_ascii=False))
        else:
            size = 0
        print(
            f"{name:36} {len(samples):>4} {statistics.median(samples):>8.1f} "
            f"{pct(samples, 95):>8.1f} {len(out):>6} {size or '':>7}"
        )
    print("\nPlan (híbrido, k=10):")
    print("\n".join("  " + line for line in plan[-4:]))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database-url", required=True)
    parser.add_argument("-n", type=int, default=50)
    args = parser.parse_args()
    asyncio.run(main(args.database_url, args.n))
