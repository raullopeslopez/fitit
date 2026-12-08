"""La migración de #411 rellena lo que ya se sabía, y nada más (docs/cantidades.md).

Lo desconocido se queda desconocido: ninguna fila de antes pasa a ser cierta.
Sólo se escribe lo que la fila ya decía (una entrada `estimated`) o lo que sólo
pudo escribir el chat (una medida tuya que no es «unidad»), y siempre hacia
menos certeza.
"""

import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import create_engine, text

from tests.unit.test_food_migration import COLUMN_MIGRATIONS, _load_migration

NEW = "664353ef9239_quantity_provenance.py"


@pytest.fixture()
def conn():
    engine = create_engine("sqlite://")
    with engine.begin() as conn:
        conn.execute(text("CREATE TABLE users (id INTEGER PRIMARY KEY)"))
        conn.execute(text("INSERT INTO users (id) VALUES (1)"))
        context = MigrationContext.configure(conn)
        with Operations.context(context):
            for filename in COLUMN_MIGRATIONS[: COLUMN_MIGRATIONS.index(NEW)]:
                _load_migration(filename).upgrade()
        conn.execute(
            text(
                "INSERT INTO foods (id, name, name_folded, source) "
                "VALUES (1, 'Lentejas', 'lentejas', 'manual')"
            )
        )
        conn.execute(
            text(
                "INSERT INTO portions (id, food_id, label, grams, is_default, user_id) VALUES "
                "(1, 1, 'plato', 300, 0, 1),"  # la estimó el chat
                "(2, 1, 'unidad', 60, 0, 1),"  # la voz o el chat: no se sabe
                "(3, 1, 'ración', 200, 0, NULL)"  # del alimento
            )
        )
        for entry_id, source in [(1, "estimated"), (2, "mcp"), (3, "manual"), (4, "voice")]:
            conn.execute(
                text(
                    "INSERT INTO log_entries (id, user_id, logged_at, log_date, food_id, "
                    "food_name_snapshot, grams, entry_source) VALUES "
                    "(:id, 1, '2026-12-01 12:00:00', '2026-12-01', 1, 'Lentejas', 300, :s)"
                ),
                {"id": entry_id, "s": source},
            )
        with Operations.context(context):
            _load_migration(NEW).upgrade()
        yield conn
    engine.dispose()


def test_an_entry_already_marked_estimated_keeps_being_an_estimate(conn):
    row = conn.execute(
        text("SELECT quantity_source, quantity_estimated FROM log_entries WHERE id = 1")
    ).one()
    assert tuple(row) == ("estimated", 1)


def test_every_other_entry_stays_unknown_never_certain(conn):
    rows = conn.execute(
        text("SELECT quantity_source, quantity_estimated FROM log_entries WHERE id > 1")
    ).all()
    assert [tuple(r) for r in rows] == [(None, None)] * 3


def test_a_house_measure_of_mine_was_the_chat_s_estimate(conn):
    row = conn.execute(text("SELECT provenance, confirmed FROM portions WHERE id = 1")).one()
    assert tuple(row) == ("estimated", 0)


def test_my_unit_and_the_food_s_portions_stay_unknown(conn):
    rows = conn.execute(
        text("SELECT provenance, confirmed FROM portions WHERE id IN (2, 3) ORDER BY id")
    ).all()
    assert [tuple(r) for r in rows] == [(None, None), (None, None)]
