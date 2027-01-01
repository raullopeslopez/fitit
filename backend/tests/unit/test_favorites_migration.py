"""La migración de los favoritos tiene que construir lo que describen los modelos.

Mismo motivo que `test_food_migration.py`: conftest levanta el esquema con
`Base.metadata.create_all`, así que la suite puede pasar contra unas tablas que
la migración nunca crea, y el desajuste sale en el deploy.
"""

import importlib.util
from pathlib import Path

import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import create_engine, inspect, text

from app.models import Base

VERSIONS = Path(__file__).resolve().parents[2] / "alembic" / "versions"
MIGRATION = "d7b1f4e92a63_add_favorites.py"
TABLES = ("favorite_foods", "favorite_dishes")


def _cargar():
    spec = importlib.util.spec_from_file_location("migration_favorites", VERSIONS / MIGRATION)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture()
def conn():
    engine = create_engine("sqlite://")
    with engine.begin() as conn:
        for table in ("users", "foods", "dishes"):
            conn.execute(text(f"CREATE TABLE {table} (id INTEGER PRIMARY KEY)"))
        with Operations.context(MigrationContext.configure(conn)):
            _cargar().upgrade()
            yield conn
    engine.dispose()


@pytest.mark.parametrize("table", TABLES)
def test_columns_and_nullability_match_the_model(conn, table):
    migrated = {c["name"]: c["nullable"] for c in inspect(conn).get_columns(table)}
    assert migrated == {c.name: c.nullable for c in Base.metadata.tables[table].columns}
    assert not any(migrated.values())


@pytest.mark.parametrize("table", TABLES)
def test_the_keys_match_the_model(conn, table):
    model = Base.metadata.tables[table]
    assert inspect(conn).get_pk_constraint(table)["constrained_columns"] == [
        c.name for c in model.primary_key
    ]
    migrated = {
        (fk["constrained_columns"][0], fk["referred_table"], fk["options"].get("ondelete"))
        for fk in inspect(conn).get_foreign_keys(table)
    }
    assert migrated == {
        (fk.parent.name, fk.column.table.name, fk.ondelete) for fk in model.foreign_keys
    }
    assert {ondelete for *_, ondelete in migrated} == {"CASCADE"}


def test_downgrade_leaves_nothing_behind(conn):
    _cargar().downgrade()
    assert not set(TABLES) & set(inspect(conn).get_table_names())


def test_the_chain_reaches_this_migration():
    assert _cargar().down_revision == "c8e3a5f19d42"
