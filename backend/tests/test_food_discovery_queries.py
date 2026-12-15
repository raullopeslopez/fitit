"""Lo que el motor de candidatos pide a la base, que la respuesta HTTP no enseña (#421).

Un número fijo de consultas pase lo que pase con k (sin N+1), y nunca
`nutrients_json`: una fila de CIQUAL guarda 1,7 KB de micronutrientes que aquí
no se usan.
"""

import asyncio
from datetime import date

from sqlalchemy import event

from app.food_alternatives import AlternativesBatchIn, alternatives
from app.food_discovery import DiscoverIn, discover
from app.models import Food
from app.naming import fold_exercise_name as fold
from tests.sinteticos import sembrar_catalogo


def _discover_logging_sql(sm, q):
    async def go():
        statements = []
        async with sm() as session:
            engine = session.bind.sync_engine

            def log(conn, cursor, statement, *args):
                statements.append(statement)

            event.listen(engine, "before_cursor_execute", log)
            try:
                out = await discover(session, 1, q)
            finally:
                event.remove(engine, "before_cursor_execute", log)
        return out, statements

    return asyncio.run(go())


def _seed(sm, n):
    async def go():
        async with sm() as session:
            for i in range(n):
                name = f"Proteico {i}"
                session.add(Food(name=name, name_folded=fold(name), kcal_100g=100, protein_100g=20))
            await session.commit()

    asyncio.run(go())


def test_query_count_does_not_grow_with_k(db_sessionmaker):
    _seed(db_sessionmaker, 40)
    q = DiscoverIn(per_100g={"protein": {"min": 10}})
    small, sql_small = _discover_logging_sql(db_sessionmaker, q.model_copy(update={"k": 2}))
    big, sql_big = _discover_logging_sql(db_sessionmaker, q.model_copy(update={"k": 30}))
    assert (len(small.candidates), len(big.candidates)) == (2, 30)
    # Historial, filas, recuento, nulos excluidos y despensa: cinco, con k=2 o k=30.
    assert len(sql_small) == len(sql_big) == 5


def test_nutrients_json_never_travels(db_sessionmaker):
    asyncio.run(sembrar_catalogo(db_sessionmaker))
    out, sql = _discover_logging_sql(db_sessionmaker, DiscoverIn())
    assert out.candidates
    assert not [s for s in sql if "nutrients_json" in s]


def test_nothing_is_written(db_sessionmaker):
    asyncio.run(sembrar_catalogo(db_sessionmaker))
    _, sql = _discover_logging_sql(db_sessionmaker, DiscoverIn(exclude=["lactosa"]))
    assert all(s.lstrip().upper().startswith("SELECT") for s in sql)


def test_alternatives_query_count_does_not_grow_with_k(db_sessionmaker):
    """Las alternativas añaden tres consultas fijas (lo tuyo, las unidades del
    envase, las raciones), no una por alimento; y una por llamada para tus notas
    (#425), no una por pregunta."""
    _seed(db_sessionmaker, 40)

    def run(k):
        async def go():
            statements = []
            async with db_sessionmaker() as session:
                engine = session.bind.sync_engine

                def log(conn, cursor, statement, *args):
                    statements.append(statement)

                event.listen(engine, "before_cursor_execute", log)
                try:
                    batch = AlternativesBatchIn(
                        queries=[{"per_100g": {"protein": {"min": 10}}, "k": k}]
                    )
                    out = await alternatives(session, 1, batch, today=date(2026, 12, 15))
                finally:
                    event.remove(engine, "before_cursor_execute", log)
            return out, statements

        return asyncio.run(go())

    small, sql_small = run(2)
    big, sql_big = run(30)
    assert (len(small.results[0].alternatives), len(big.results[0].alternatives)) == (2, 30)
    assert len(sql_small) == len(sql_big) == 9
    assert sum("profile_notes" in s for s in sql_big) == 1
    assert all(s.lstrip().upper().startswith("SELECT") for s in sql_big)
