"""La migración de actividad tiene que construir lo que describen los modelos (#428).

Mismo motivo que `test_daily_steps_migration.py`: conftest crea el esquema con
`create_all`, así que un desajuste entre migración y modelo sólo saldría en el
deploy. Y la migración es **aditiva**: el histórico de entrenos no gana ninguna
cifra que nadie midió (ni duración, ni fuente).
"""

import importlib.util
from pathlib import Path

import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import create_engine, inspect, text

from app.models import Base

BACKEND = Path(__file__).resolve().parents[2]
VERSIONS = BACKEND / "alembic" / "versions"
MIGRATION = "a7c3e91f5b20_add_activity_blocks.py"
TABLES = ("activity_blocks", "activity_changes")


def _module(name):
    spec = importlib.util.spec_from_file_location(name, VERSIONS / MIGRATION)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def migrated():
    module = _module("migration_activity")
    engine = create_engine("sqlite://")
    with engine.begin() as conn:
        conn.execute(text("CREATE TABLE users (id INTEGER PRIMARY KEY)"))
        conn.execute(text("CREATE TABLE mcp_operations (id INTEGER PRIMARY KEY)"))
        conn.execute(
            text("CREATE TABLE workouts (id INTEGER PRIMARY KEY, day_id INTEGER, name VARCHAR(80))")
        )
        conn.execute(text("INSERT INTO workouts (id, day_id, name) VALUES (1, 1, 'Pierna')"))
        context = MigrationContext.configure(conn)
        with Operations.context(context):
            module.upgrade()
        inspector = inspect(conn)
        schema = {
            t: {c["name"]: c["nullable"] for c in inspector.get_columns(t)}
            for t in (*TABLES, "workouts")
        }
        historico = conn.execute(text("SELECT source FROM workouts WHERE id = 1")).scalar()
    engine.dispose()
    return schema, historico


@pytest.mark.parametrize("table", TABLES)
def test_columns_and_nullability_match_the_models(migrated, table):
    schema, _ = migrated
    model = {c.name: c.nullable for c in Base.metadata.tables[table].columns}
    assert schema[table] == model


def test_workouts_gain_a_nullable_source(migrated):
    schema, _ = migrated
    assert schema["workouts"]["source"] is True
    assert Base.metadata.tables["workouts"].columns["source"].nullable is True


def test_history_gets_no_invented_source(migrated):
    """Un entreno de antes no se sabe de dónde vino: NULL, no 'app'."""
    _, historico = migrated
    assert historico is None


def test_unknowns_are_nullable_and_the_duration_is_not(migrated):
    schema, _ = migrated
    bloques = schema["activity_blocks"]
    for campo in (
        "speed_min_kmh",
        "speed_max_kmh",
        "distance_km",
        "incline_pct",
        "intensity",
        "in_step_count",
    ):
        assert bloques[campo] is True, campo
    for campo in ("workout_id", "kind", "duration_min_s", "duration_max_s", "duration_exact"):
        assert bloques[campo] is False, campo


def test_the_chain_reaches_this_migration():
    assert _module("migration_activity_chain").down_revision == "e5b9d3a7c418"
