"""La migración de dónde compras, contra el modelo."""

import importlib.util
from pathlib import Path

from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import create_engine, inspect, text

from app.models import Base

VERSIONS = Path(__file__).resolve().parents[2] / "alembic" / "versions"
MIGRATION = "c8e3a5f19d42_users_shops.py"
ASKED = "a7c4e2f9b061_users_shops_asked.py"


def _migrated(migration=MIGRATION):
    spec = importlib.util.spec_from_file_location("migration_users_shops", VERSIONS / migration)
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


def test_the_asked_column_matches_the_model_and_starts_unasked():
    columns, module = _migrated(ASKED)
    model = Base.metadata.tables["users"].columns["shops_asked"]
    assert columns["shops_asked"]["nullable"] is model.nullable is False
    assert columns["shops_asked"]["default"] == "0"
    assert module.down_revision == "e5a90c3d7f18"
