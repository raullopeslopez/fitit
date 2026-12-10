"""Las cinco migraciones de P0 (#409–#414), en cadena y de ida y vuelta (#415).

`test_migrations.py` ya exige una sola cabeza y que todo cuelgue de la base;
`test_food_migration.py`, que modelo y migración digan lo mismo. Aquí, lo que
ninguno dice: el orden en que P0 se encadenó al integrarse, y que cada una baja
y vuelve a subir sobre SQLite sin perder las filas que ya había.
"""

import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import create_engine, inspect, text

from tests.unit.test_food_migration import COLUMN_MIGRATIONS, _load_migration
from tests.unit.test_migrations import _scripts

P0 = [
    ("664353ef9239", "664353ef9239_quantity_provenance.py"),
    ("a6c3e8d1f925", "a6c3e8d1f925_food_product_identity.py"),
    ("fd1089ffe2ad", "fd1089ffe2ad_entry_weight_basis_volume.py"),
    ("b4d7e2a9c613", "b4d7e2a9c613_food_provenance_and_changes.py"),
    ("c2f5a8e1d374", "c2f5a8e1d374_food_packages.py"),
]


def test_p0_is_one_chain_on_top_of_what_was_there():
    scripts = _scripts()
    assert scripts.get_revision(P0[0][0]).down_revision == "b9d2e6f1a487"
    for (parent, _), (child, _) in zip(P0, P0[1:], strict=False):
        assert scripts.get_revision(child).down_revision == parent, child
    # Nada más cuelga de ninguna de ellas salvo la siguiente: no hay rama.
    for revision, _ in P0:
        assert len(scripts.get_revision(revision).nextrev) <= 1, revision


def test_the_food_migration_list_walks_p0_in_the_same_order():
    start = COLUMN_MIGRATIONS.index(P0[0][1])
    assert list(COLUMN_MIGRATIONS[start : start + len(P0)]) == [f for _, f in P0]


def _snapshot(conn):
    inspector = inspect(conn)
    return {
        t: sorted(c["name"] for c in inspector.get_columns(t)) for t in inspector.get_table_names()
    }


@pytest.mark.parametrize("filename", [f for _, f in P0])
def test_each_p0_migration_goes_down_and_up_again_keeping_the_rows(filename):
    engine = create_engine("sqlite://")
    with engine.begin() as conn:
        conn.execute(text("CREATE TABLE users (id INTEGER PRIMARY KEY)"))
        conn.execute(text("INSERT INTO users (id) VALUES (1)"))
        context = MigrationContext.configure(conn)
        upto = COLUMN_MIGRATIONS.index(filename)
        with Operations.context(context):
            for earlier in COLUMN_MIGRATIONS[:upto]:
                _load_migration(earlier).upgrade()
            conn.execute(
                text(
                    "INSERT INTO foods (id, user_id, name, name_folded, source, kcal_100g) "
                    "VALUES (1, 1, 'Lentejas', 'lentejas', 'manual', 116)"
                )
            )
            conn.execute(
                text(
                    "INSERT INTO log_entries (id, user_id, logged_at, log_date, food_id, "
                    "food_name_snapshot, grams, entry_source, kcal) VALUES "
                    "(1, 1, '2026-12-01 12:00:00', '2026-12-01', 1, 'Lentejas', 300, "
                    "'manual', 348)"
                )
            )
            before = _snapshot(conn)
            migration = _load_migration(filename)
            migration.upgrade()
            after = _snapshot(conn)
            assert after != before
            migration.downgrade()
            assert _snapshot(conn) == before
            migration.upgrade()
            assert _snapshot(conn) == after
        food = conn.execute(text("SELECT name, kcal_100g FROM foods")).one()
        entry = conn.execute(text("SELECT grams, kcal FROM log_entries")).one()
    engine.dispose()
    assert tuple(food) == ("Lentejas", 116)
    assert tuple(entry) == (300, 348)
