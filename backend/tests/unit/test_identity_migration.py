"""La migración de identidades externas construye lo que describe el modelo.

Mismo motivo que `test_food_migration.py`: los tests levantan el esquema con
`create_all`, así que sin esto un desajuste sólo saldría en el deploy.
"""

import importlib.util
from pathlib import Path

from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import create_engine, inspect, text

from app.models import Base

VERSIONS = Path(__file__).resolve().parents[2] / "alembic" / "versions"
MIGRATION = "e3b7c91d4a26_add_external_identities.py"
TABLE = "external_identities"


def _migrated():
    spec = importlib.util.spec_from_file_location("migration_identities", VERSIONS / MIGRATION)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    engine = create_engine("sqlite://")
    with engine.begin() as conn:
        conn.execute(text("CREATE TABLE users (id INTEGER PRIMARY KEY)"))
        with Operations.context(MigrationContext.configure(conn)):
            module.upgrade()
        inspector = inspect(conn)
        columns = {c["name"]: c["nullable"] for c in inspector.get_columns(TABLE)}
        primary_key = inspector.get_pk_constraint(TABLE)["constrained_columns"]
        uniques = [u["column_names"] for u in inspector.get_unique_constraints(TABLE)]
    engine.dispose()
    return columns, primary_key, uniques


def test_columns_and_nullability_match_the_model():
    columns, _, _ = _migrated()
    model = Base.metadata.tables[TABLE].columns
    assert columns == {c.name: c.nullable for c in model}


def test_the_identity_is_issuer_and_subject_and_one_per_user_and_issuer():
    _, primary_key, uniques = _migrated()
    assert primary_key == ["issuer", "subject"]
    assert ["issuer", "user_id"] in uniques
