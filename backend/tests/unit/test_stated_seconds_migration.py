"""`workouts.stated_seconds` (#519): la migración dice lo mismo que el modelo, y
al histórico no se le inventa una duración que nadie dijo."""

import importlib.util
from pathlib import Path

from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import create_engine, inspect, text

from app.models import Base

MIGRATION = Path(__file__).resolve().parents[2] / "alembic" / "versions" / "c5b8e2f94a17_workout_stated_seconds.py"


def test_workouts_gain_a_nullable_length_and_history_has_none():
    spec = importlib.util.spec_from_file_location("migration_stated_seconds", MIGRATION)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    engine = create_engine("sqlite://")
    with engine.begin() as conn:
        conn.execute(text("CREATE TABLE workouts (id INTEGER PRIMARY KEY, name VARCHAR(80))"))
        conn.execute(text("INSERT INTO workouts (id) VALUES (1)"))
        with Operations.context(MigrationContext.configure(conn)):
            module.upgrade()
        columns = {c["name"]: c for c in inspect(conn).get_columns("workouts")}
        historico = conn.execute(text("SELECT stated_seconds FROM workouts WHERE id = 1")).scalar()
    engine.dispose()
    model = Base.metadata.tables["workouts"].columns["stated_seconds"]
    assert columns["stated_seconds"]["nullable"] is True and model.nullable is True
    assert historico is None
