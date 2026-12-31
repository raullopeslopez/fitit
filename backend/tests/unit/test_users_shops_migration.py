"""La migración de dónde compras, contra el modelo."""

import importlib.util
from pathlib import Path

from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import create_engine, inspect, text

from app.models import Base

VERSIONS = Path(__file__).resolve().parents[2] / "alembic" / "versions"
MIGRATION = "c8e3a5f19d42_users_shops.py"


def _migrated():
    spec = importlib.util.spec_from_file_location("migration_users_shops", VERSIONS / MIGRATION)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    engine = create_engine("sqlite://")
    with engine.begin() as conn:
        conn.execute(text("CREATE TABLE users (id INTEGER PRIMARY KEY)"))
        context = MigrationContext.configure(conn)
        with Operations.context(context):
            module.upgrade()
        columns = {c["name"]: c for c in inspect(conn).get_columns("users")}
    engine.dispose()
    return columns, module


def test_the_shops_column_matches_the_model():
    columns, _ = _migrated()
    model = Base.metadata.tables["users"].columns["shops"]
    assert columns["shops"]["nullable"] is model.nullable is True


def test_the_chain_reaches_this_migration():
    _, module = _migrated()
    assert module.down_revision == "b4d6f1a83c27"
