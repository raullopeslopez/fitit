"""`sets.source` (#441): la migración dice lo mismo que el modelo, y el histórico
no gana un origen que nadie registró."""

import importlib.util
from pathlib import Path

from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import create_engine, inspect, text

from app.models import Base

MIGRATION = Path(__file__).resolve().parents[2] / "alembic" / "versions" / "b3e8f1a2c947_add_set_source.py"


def test_sets_gain_a_nullable_source_and_history_stays_unknown():
    spec = importlib.util.spec_from_file_location("migration_set_source", MIGRATION)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    engine = create_engine("sqlite://")
    with engine.begin() as conn:
        conn.execute(text("CREATE TABLE sets (id INTEGER PRIMARY KEY, reps INTEGER)"))
        conn.execute(text("INSERT INTO sets (id, reps) VALUES (1, 8)"))
        with Operations.context(MigrationContext.configure(conn)):
            module.upgrade()
        columns = {c["name"]: c for c in inspect(conn).get_columns("sets")}
        historico = conn.execute(text("SELECT source FROM sets WHERE id = 1")).scalar()
    engine.dispose()
    model = Base.metadata.tables["sets"].columns["source"]
    assert columns["source"]["nullable"] is True and model.nullable is True
    assert columns["source"]["type"].length == model.type.length == 8
    assert historico is None
