"""Benchmark del descubrimiento de alimentos, reproducible (#426).

Siembra un catálogo sintético con la forma del de producción (medido el
2026-12-13: 3.185 CIQUAL con grupo, 7.865 Open Food Facts sin grupo, el 64 % sin
fibra) y dos usuarios sintéticos: uno con 31 días de diario (220 entradas, ~107
alimentos distintos) y sus notas de sugerencias, y otro con alimentos propios que
no deben aparecer. Después, por modo, mide en caliente las mismas funciones que
sirven a la app y al chat, con la sonda de producción (`app.discovery_metrics`):

- `discover` (lo que sirve `POST /foods/discover`), k = 10;
- `alternatives` con una pregunta (lo que sirve `discover_foods`), k = 6;
- `alternatives` con tres preguntas, el máximo de una llamada;
- `search_foods`, de referencia.

Imprime p50 y p95 en ms, sentencias SQL por llamada, filas devueltas, bytes de la
respuesta y llamadas del backend a la red (tienen que ser 0). Guía y objetivo
(p95 ≤ 500 ms): docs/benchmark-descubrimiento.md.

    uv run python -m scripts.bench_discovery            # SQLite desechable: ensayo
    uv run python -m scripts.bench_discovery --database-url "<cadena de fitit_dev>"

**Nunca contra producción.** Se niega si el nombre de la base no dice `dev`,
`bench` o `test`, si el host es de Render, o si hay usuarios con diario que no
son suyos (los de QA de `fitit_dev` se aceptan uno a uno con `--accept-user`).
No borra el esquema ni toca nada que no sembró, y al acabar borra lo sembrado
(`--keep` para dejarlo).
"""

from __future__ import annotations

import argparse
import asyncio
import random
import statistics
import sys
import tempfile
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.parse import urlsplit

import httpx
from pydantic import BaseModel
from sqlalchemy import delete, func, inspect, or_, select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app import food_search
from app.auth import hash_password
from app.config import Settings
from app.discovery_metrics import measure
from app.food_alternatives import AlternativesBatchIn, alternatives
from app.food_discovery import DiscoverBatchIn, DiscoverIn, discover, discover_batch
from app.models import Base, Food, LogEntry, User
from app.naming import fold_exercise_name as fold
from app.nutrition import food_log_date

PREFIX = "bench-synth-"  # usuarios que siembra este script, y sólo esos
REF = "bench:"  # `source_ref` de su catálogo
MODES = ("habitual", "hibrido", "descubrimiento")
SUBGRUPOS = ["0101", "0204", "0301", "0401", "0404", "0411", "0501", "0601", "0701", "0801"]
MARCAS = ["Granja Ficticia", "Súper Ficticio", "Marca Inventada", "Lácteos Sintéticos"]
PALABRAS = ["pollo", "yogur", "queso", "pan", "leche", "atún", "arroz", "huevo", "pavo", "skyr"]
NOTAS = "Sugerencias: híbrido\nNo sugerir: sardinas"
SAFE_NAME = ("dev", "bench", "test")


class Refused(Exception):
    """El destino no es una base desechable: no se siembra nada."""


def normalize(url: str) -> str:
    return url if url.startswith("sqlite") else Settings._normalize_database_url(url)


def check_target(url: str) -> None:
    """Lo que se ve en la cadena, antes de conectar."""
    if url.startswith("sqlite"):
        return
    parts = urlsplit(url)
    host = (parts.hostname or "").lower()
    name = parts.path.lstrip("/").lower()
    if "render.com" in host or "onrender" in host:
        raise Refused(f"el host {host} es de Render: aquí sólo bases desechables")
    if not any(s in name for s in SAFE_NAME):
        raise Refused(
            f"la base «{name or '?'}» no parece desechable (su nombre no dice {'/'.join(SAFE_NAME)})"
        )


async def check_users(session, accepted: set[str]) -> None:
    """Nadie con diario salvo los sintéticos de este script o los aceptados."""
    others = (
        await session.execute(
            select(func.count(func.distinct(User.id)))
            .join(LogEntry, LogEntry.user_id == User.id)
            .where(~User.username.startswith(PREFIX), User.username.not_in(accepted or {""}))
        )
    ).scalar_one()
    if others:
        raise Refused(
            f"hay {others} usuario(s) con diario que no son sintéticos; "
            "si son cuentas de QA, acéptalas con --accept-user <nombre>"
        )


def ean13(base12: str) -> str:
    suma = sum(int(d) * (3 if i % 2 else 1) for i, d in enumerate(base12))
    return base12 + str((10 - suma % 10) % 10)


def _food(rng, i, *, source, user_id=None):
    kcal = rng.uniform(20, 600)
    name = f"{rng.choice(PALABRAS)} sintético {source} {i}"
    off = source == "off"
    brand = rng.choice(MARCAS) if off or user_id else None
    return Food(
        user_id=user_id,
        name=name,
        name_folded=fold(name),
        brand=brand,
        brand_folded=fold(brand) if brand else None,
        # Prefijo GS1 200, de circulación restringida: no choca con nada real.
        barcode=ean13(f"2009{i:08d}") if off else None,
        source=source,
        source_ref=f"{REF}{source}-{i}" if user_id is None else None,
        # Los nulos con la proporción de producción: el catálogo comercial no
        # tiene grupo, y un 0,7 % sin proteína; CIQUAL, un 3 % sin kcal.
        kcal_100g=None if (source == "ciqual" and rng.random() < 0.03) else kcal,
        protein_100g=None if rng.random() < 0.007 else rng.uniform(0, 35),
        fat_100g=rng.uniform(0, 30),
        carbs_100g=rng.uniform(0, 70),
        fiber_100g=None if (off and rng.random() < 0.64) else rng.uniform(0, 8),
        group_code=None if off or user_id else "0" + str(rng.randint(1, 9)),
        subgroup_code=None if off or user_id else rng.choice(SUBGRUPOS),
        package_grams=rng.choice([125, 250, 500, None]) if off else None,
    )


async def seed(sm, rng, *, ciqual: int, off: int, today) -> int:
    async with sm() as session:
        me = User(username=PREFIX + "me", password_hash=hash_password("x"), profile_notes=NOTAS)
        other = User(username=PREFIX + "other", password_hash=hash_password("x"))
        session.add_all([me, other])
        await session.flush()
        catalogue = [_food(rng, i, source="ciqual") for i in range(ciqual)]
        catalogue += [_food(rng, i, source="off") for i in range(off)]
        mine = [_food(rng, i, source="manual", user_id=me.id) for i in range(25)]
        theirs = [_food(rng, i, source="manual", user_id=other.id) for i in range(25)]
        session.add_all(catalogue + mine + theirs)
        await session.flush()
        eaten = rng.sample(catalogue, min(82, len(catalogue))) + mine
        for n in range(220):
            day = today - timedelta(days=n % 31)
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


async def cleanup(sm) -> None:
    """Sólo lo sembrado: usuarios con el prefijo, lo suyo, y el catálogo `bench:`."""
    async with sm() as session:
        ids = select(User.id).where(User.username.startswith(PREFIX))
        await session.execute(delete(LogEntry).where(LogEntry.user_id.in_(ids)))
        await session.execute(
            delete(Food).where(or_(Food.user_id.in_(ids), Food.source_ref.startswith(REF)))
        )
        await session.execute(delete(User).where(User.username.startswith(PREFIX)))
        await session.commit()


@dataclass
class Row:
    name: str
    ms: list[float]
    sql: int
    returned: int
    bytes: int
    web: int

    @property
    def p50(self) -> float:
        return statistics.median(self.ms)

    @property
    def p95(self) -> float:
        ordered = sorted(self.ms)
        return ordered[min(len(ordered) - 1, round(0.95 * (len(ordered) - 1)))]


async def run(sm, name, call, *, n, warmup, web) -> Row:
    """`warmup` vueltas sin contar (motor caliente), después `n` medidas."""
    ms, probe, out = [], None, None
    for i in range(warmup + n):
        async with sm() as session:
            async with measure(session, "bench") as probe:
                out = await call(session)
                if isinstance(out, BaseModel):
                    probe.answer(out)
        if i >= warmup:
            ms.append(probe.ms)
    returned = sum(q.returned for q in probe.questions) if probe.questions else len(out)
    return Row(name, ms, probe.sql, returned, probe.bytes, len(web))


async def bench(url: str, *, n=50, warmup=5, ciqual=3185, off=7865, accepted=(), keep=False):
    url = normalize(url)
    check_target(url)
    engine = create_async_engine(url)
    sm = async_sessionmaker(engine, expire_on_commit=False)
    today = food_log_date(datetime.now(UTC))
    web: list[str] = []
    real_send = httpx.AsyncClient.send

    async def count_send(self, request, *args, **kwargs):
        web.append(request.url.host)
        return await real_send(self, request, *args, **kwargs)

    try:
        async with engine.begin() as conn:
            has_schema = await conn.run_sync(lambda c: inspect(c).has_table("users"))
            if not has_schema:
                if not url.startswith("sqlite"):
                    raise Refused("la base no tiene el esquema: migra con alembic upgrade head")
                await conn.run_sync(Base.metadata.create_all)
        async with sm() as session:
            await check_users(session, set(accepted))
        await cleanup(sm)  # de una vuelta anterior que se cortara
        uid = await seed(sm, random.Random(426), ciqual=ciqual, off=off, today=today)
        if engine.dialect.name == "postgresql":
            async with engine.begin() as conn:
                await conn.exec_driver_sql("ANALYZE foods")
                await conn.exec_driver_sql("ANALYZE log_entries")

        def engine_call(mode):
            q = DiscoverIn(mode=mode, protein_per_100kcal_min=8, k=10)
            return lambda s: discover(s, uid, q, today=today)

        def alt_call(mode):
            batch = AlternativesBatchIn(
                queries=[{"mode": mode, "per_100g": {"protein": {"min": 10}}, "k": 6}]
            )
            return lambda s: alternatives(s, uid, batch, today=today)

        three = AlternativesBatchIn(
            queries=[
                {"family": "lacteo", "k": 3},
                {"protein_per_100kcal_min": 8, "meal_slot": "snack", "k": 3},
                {"mode": "descubrimiento", "per_amount": {"kcal": {"max": 250}}, "k": 3},
            ]
        )
        batch3 = DiscoverBatchIn(queries=[{"mode": m, "k": 10} for m in MODES])
        calls = []
        for mode in MODES:
            calls.append((f"discover {mode} k=10", engine_call(mode)))
            calls.append((f"alternatives {mode} k=6", alt_call(mode)))
        calls += [
            ("alternatives 3 preguntas", lambda s: alternatives(s, uid, three, today=today)),
            ("discover_batch 3 modos", lambda s: discover_batch(s, uid, batch3, today=today)),
            ("search_foods (referencia)", lambda s: food_search.search(s, uid, "pollo")),
        ]
        httpx.AsyncClient.send = count_send
        try:
            rows = [await run(sm, name, c, n=n, warmup=warmup, web=web) for name, c in calls]
        finally:
            httpx.AsyncClient.send = real_send
        async with sm() as session:
            shared = (
                await session.execute(select(func.count(Food.id)).where(Food.user_id.is_(None)))
            ).scalar_one()
        return rows, {"dialect": engine.dialect.name, "shared_foods": shared, "n": n}
    finally:
        if not keep:
            try:
                await cleanup(sm)
            except Exception:  # sin esquema no hay nada que limpiar
                pass
        await engine.dispose()


def report(rows: list[Row], meta: dict) -> str:
    lines = [
        f"{meta['dialect']} · {meta['shared_foods']} alimentos de catálogo · n={meta['n']} en caliente",
        f"{'llamada':30} {'p50 ms':>8} {'p95 ms':>8} {'sql':>4} {'filas':>6} {'bytes':>7} {'red':>4}",
    ]
    for r in rows:
        lines.append(
            f"{r.name:30} {r.p50:>8.1f} {r.p95:>8.1f} {r.sql:>4} {r.returned:>6} {r.bytes:>7} {r.web:>4}"
        )
    worst = max(r.p95 for r in rows)
    lines.append(f"p95 peor: {worst:.1f} ms (objetivo ≤ 500 ms) · red: {sum(r.web for r in rows)}")
    return "\n".join(lines)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--database-url", help="sin ella, un SQLite desechable (ensayo)")
    parser.add_argument("-n", type=int, default=50, help="medidas por llamada")
    parser.add_argument("--warmup", type=int, default=5, help="vueltas sin contar")
    parser.add_argument("--ciqual", type=int, default=3185)
    parser.add_argument("--off", type=int, default=7865)
    parser.add_argument("--accept-user", action="append", default=[], metavar="NOMBRE")
    parser.add_argument("--keep", action="store_true", help="no borrar lo sembrado")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):  # la consola de Windows no es UTF-8
        sys.stdout.reconfigure(encoding="utf-8")

    tmp = None
    url = args.database_url
    if not url:
        tmp = tempfile.TemporaryDirectory(prefix="bench-discovery-")
        url = "sqlite+aiosqlite:///" + (Path(tmp.name) / "bench.db").as_posix()
    try:
        rows, meta = asyncio.run(
            bench(
                url,
                n=args.n,
                warmup=args.warmup,
                ciqual=args.ciqual,
                off=args.off,
                accepted=args.accept_user,
                keep=args.keep,
            )
        )
    except Refused as e:
        print(f"No se ejecuta: {e}", file=sys.stderr)
        return 2
    finally:
        if tmp:
            tmp.cleanup()
    print(report(rows, meta))
    if tmp:
        print("SQLite desechable: sirve de ensayo, no representa Postgres.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
