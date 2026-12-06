"""La migración de la pauta, contra el modelo."""

import importlib.util
from pathlib import Path

from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import create_engine, inspect, text

from app.models import Base

VERSIONS = Path(__file__).resolve().parents[2] / "alembic" / "versions"
MIGRATION = "b5d2e8f41a67_add_pautas.py"
TABLAS = ("pautas", "pauta_entries")
# Las que vinieron después a tocar estas tablas, en orden.
POSTERIORES = ("e8b3f1a6d274_cooking_slots.py",)

PREVIAS = (
    "CREATE TABLE users (id INTEGER PRIMARY KEY)",
    "CREATE TABLE dishes (id INTEGER PRIMARY KEY)",
    # La de los huecos de cocina toca también el plan.
    "CREATE TABLE plan_entries (id INTEGER PRIMARY KEY, dish_id INTEGER NOT NULL)",
)


def _load(nombre):
    spec = importlib.util.spec_from_file_location(nombre.removesuffix(".py"), VERSIONS / nombre)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _migrated():
    module = _load(MIGRATION)

    engine = create_engine("sqlite://")
    with engine.begin() as conn:
        for sentencia in PREVIAS:
            conn.execute(text(sentencia))
        context = MigrationContext.configure(conn)
        with Operations.context(context):
            module.upgrade()
            for posterior in POSTERIORES:
                _load(posterior).upgrade()
        inspector = inspect(conn)
        schema = {
            tabla: {c["name"]: c["nullable"] for c in inspector.get_columns(tabla)}
            for tabla in TABLAS
        }
    engine.dispose()
    return schema, module


def test_columns_and_nullability_match_the_model():
    schema, _ = _migrated()
    for tabla in TABLAS:
        model = {c.name: c.nullable for c in Base.metadata.tables[tabla].columns}
        assert schema[tabla] == model, tabla


def test_a_slot_of_the_pauta_without_a_dish_is_a_cooking_slot():
    """Una casilla sin plato es un hueco de cocina (fase 3b de la consulta,
    `docs/mcp-diseno.md` §9): guarda su parte del día. Antes no se guardaba y
    la elegía el generador; lo que la pauta del PDF calla sigue siendo eso, una
    casilla que no se escribe, no una sin plato."""
    schema, _ = _migrated()
    assert schema["pauta_entries"]["dish_id"] is True


def test_the_chain_reaches_this_migration():
    _, module = _migrated()
    assert module.down_revision == "d3f7a1c9e254"
