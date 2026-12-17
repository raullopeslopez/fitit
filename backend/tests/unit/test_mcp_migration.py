"""La migración del MCP construye lo que describen los modelos.

Mismo motivo que `test_identity_migration.py`: los tests levantan el esquema con
`create_all`, así que sin esto un desajuste sólo saldría en el deploy.
"""

import importlib.util
from pathlib import Path

import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import create_engine, inspect, text

from app.models import Base

VERSIONS = Path(__file__).resolve().parents[2] / "alembic" / "versions"
MIGRATIONS = (
    "e3b7c91d4a26_add_external_identities.py",
    "a7c4e9f2b318_mcp_writes_and_feedback.py",
    # `mcp_feedback.attempt_id`: la nota apunta a la traza de una importación.
    "f2c7d84a1b53_feedback_attempt.py",
)
TABLES = ("mcp_grants", "mcp_operations", "mcp_feedback")


def _load(filename):
    spec = importlib.util.spec_from_file_location(f"migration_{filename}", VERSIONS / filename)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _run(*, downgrade=False):
    engine = create_engine("sqlite://")
    with engine.begin() as conn:
        conn.execute(text("CREATE TABLE users (id INTEGER PRIMARY KEY)"))
        conn.execute(text("CREATE TABLE log_entries (id INTEGER PRIMARY KEY, grams FLOAT)"))
        with Operations.context(MigrationContext.configure(conn)):
            for filename in MIGRATIONS:
                _load(filename).upgrade()
            if downgrade:
                for filename in reversed(MIGRATIONS[1:]):
                    _load(filename).downgrade()
        inspector = inspect(conn)
        tables = set(inspector.get_table_names())
        schema = {
            table: {c["name"]: c["nullable"] for c in inspector.get_columns(table)}
            for table in TABLES
            if table in tables
        }
        schema["log_entries"] = {c["name"] for c in inspector.get_columns("log_entries")}
        uniques = (
            inspector.get_unique_constraints("mcp_operations") if "mcp_operations" in tables else []
        )
        indexes = (
            {i["name"]: i for i in inspector.get_indexes("mcp_feedback")}
            if "mcp_feedback" in tables
            else {}
        )
        uniques = (uniques, indexes)
    engine.dispose()
    return schema, uniques


@pytest.mark.parametrize("table", TABLES)
def test_columns_and_nullability_match_the_model(table):
    schema, _ = _run()
    assert schema[table] == {c.name: c.nullable for c in Base.metadata.tables[table].columns}


def test_an_entry_can_point_at_the_operation_that_logged_it():
    schema, _ = _run()
    assert "mcp_operation_id" in schema["log_entries"]


def test_a_request_id_is_unique_per_user_client_and_tool():
    _, (uniques, _) = _run()
    assert ["user_id", "client_id", "tool", "request_id"] in [u["column_names"] for u in uniques]


def test_there_is_one_open_incident_per_fingerprint():
    _, (_, indexes) = _run()
    incident = indexes["uq_mcp_feedback_open_incident"]
    assert incident["unique"]
    assert incident["column_names"] == ["user_id", "fingerprint"]


def test_it_downgrades_to_what_was_there():
    schema, _ = _run(downgrade=True)
    assert set(schema) == {"log_entries"}
    assert schema["log_entries"] == {"id", "grams"}
