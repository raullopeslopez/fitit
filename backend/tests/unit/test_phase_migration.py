"""La migración de las fases, contra el modelo, y lo que rellena (#477)."""

import importlib.util
from datetime import date
from pathlib import Path

from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import create_engine, inspect, text

from app.models import Base

VERSIONS = Path(__file__).resolve().parents[2] / "alembic" / "versions"
MIGRATION = "c6a2f9d4e183_add_phases.py"


def _module():
    spec = importlib.util.spec_from_file_location("migration_phases", VERSIONS / MIGRATION)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _migrated(*users):
    engine = create_engine("sqlite://")
    with engine.begin() as conn:
        conn.execute(
            text(
                "CREATE TABLE users (id INTEGER PRIMARY KEY, goal VARCHAR(12), "
                "plan_started_on DATE, created_at TIMESTAMP)"
            )
        )
        for u in users:
            conn.execute(
                text(
                    "INSERT INTO users (id, goal, plan_started_on, created_at) "
                    "VALUES (:id, :goal, :plan, :created)"
                ),
                u,
            )
        with Operations.context(MigrationContext.configure(conn)):
            _module().upgrade()
        columns = {c["name"]: c["nullable"] for c in inspect(conn).get_columns("phases")}
        rows = conn.execute(text("SELECT user_id, kind, started_on FROM phases ORDER BY user_id")).all()
    engine.dispose()
    return columns, rows


def test_columns_and_nullability_match_the_model():
    columns, _ = _migrated()
    model = {c.name: c.nullable for c in Base.metadata.tables["phases"].columns}
    assert columns == model


def test_a_goal_becomes_the_current_phase_and_nobody_else_gets_one():
    _, rows = _migrated(
        {"id": 1, "goal": "cut", "plan": None, "created": "2026-07-27 10:00:00"},
        {"id": 2, "goal": "gain", "plan": "2026-11-03", "created": "2026-07-01 10:00:00"},
        {"id": 3, "goal": None, "plan": None, "created": "2026-07-01 10:00:00"},
    )
    assert [(u, k, str(d)) for u, k, d in rows] == [
        (1, "cut", "2026-07-27"),
        (2, "gain", "2026-11-03"),
    ]


def test_the_chain_reaches_this_migration():
    assert _module().down_revision == "b3e8f1a2c947"
