"""La migración de la ficha, contra el modelo."""

import importlib.util
from pathlib import Path

from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import create_engine, inspect, text

from app.models import Base

VERSIONS = Path(__file__).resolve().parents[2] / "alembic" / "versions"
MIGRATION = "d4e7a2c9b150_profile_notes.py"


def _migrated():
    spec = importlib.util.spec_from_file_location("migration_profile_notes", VERSIONS / MIGRATION)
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


def test_the_notes_column_matches_the_model():
    columns, _ = _migrated()
    model = Base.metadata.tables["users"].columns["profile_notes"]
    assert columns["profile_notes"]["nullable"] is model.nullable is True


def test_the_chain_reaches_this_migration():
    _, module = _migrated()
    assert module.down_revision == "c5e1a9d7f342"
