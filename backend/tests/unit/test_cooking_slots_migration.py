"""La migración de los huecos de cocina, contra el modelo."""

import importlib.util
from pathlib import Path

from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import create_engine, inspect, text

from app.models import Base

VERSIONS = Path(__file__).resolve().parents[2] / "alembic" / "versions"
MIGRATION = "e8b3f1a6d274_cooking_slots.py"


def _migrated():
    spec = importlib.util.spec_from_file_location("migration_cooking_slots", VERSIONS / MIGRATION)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    engine = create_engine("sqlite://")
    with engine.begin() as conn:
        conn.execute(text("CREATE TABLE pauta_entries (id INTEGER PRIMARY KEY, dish_id INTEGER NOT NULL)"))
        conn.execute(
            text(
                "CREATE TABLE plan_entries (id INTEGER PRIMARY KEY, dish_id INTEGER NOT NULL, "
                "grams_json TEXT)"
            )
        )
        context = MigrationContext.configure(conn)
        with Operations.context(context):
            module.upgrade()
        columns = {
            table: {c["name"]: c for c in inspect(conn).get_columns(table)}
            for table in ("pauta_entries", "plan_entries")
        }
    engine.dispose()
    return columns, module


def test_a_meal_may_have_no_dish_in_the_migration_and_the_model():
    columns, _ = _migrated()
    for table in ("pauta_entries", "plan_entries"):
        model = Base.metadata.tables[table].columns["dish_id"]
        assert columns[table]["dish_id"]["nullable"] is model.nullable is True, table


def test_the_reserved_part_column_matches_the_model():
    columns, _ = _migrated()
    model = Base.metadata.tables["plan_entries"].columns["reserved_json"]
    assert columns["plan_entries"]["reserved_json"]["nullable"] is model.nullable is True


def test_the_chain_reaches_this_migration():
    _, module = _migrated()
    assert module.down_revision == "d4e7a2c9b150"
