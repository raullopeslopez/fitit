"""La migración de platos tiene que construir lo que describen los modelos.

Mismo motivo y misma forma que `test_food_migration.py`: conftest levanta el
esquema de los tests con `Base.metadata.create_all`, así que la suite entera
puede pasar contra modelos que la migración nunca crea, y el desajuste sale en
el deploy.

Lo que se fija aquí, además de la paridad:

- **`basis` es NOT NULL.** Un plato que no dice si se pesa en crudo o en
  cocinado es un plato que miente a medias, y la diferencia entre las dos es de
  un cuarto del peso en una carne.
- **`dish_id` en `log_entries` es nullable y no cascadea.** Los macros de la
  entrada ya están congelados: perder el puntero no puede perder la fila.
"""

import importlib.util
from pathlib import Path

from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import create_engine, inspect, text

from app.models import Base

BACKEND = Path(__file__).resolve().parents[2]
VERSIONS = BACKEND / "alembic" / "versions"

MIGRATION = "c4e8b21d7f09_add_dishes.py"
# Las que tocan después una columna de estas tablas, en orden. Mismo criterio
# que `COLUMN_MIGRATIONS` en `test_food_migration.py`: sin ellas la paridad se
# compara contra unos modelos que ya no son los que la cadena construye.
POSTERIORES = (
    # `dishes.slots` / `is_block` y la banda de `dish_ingredients`, que es lo
    # que el generador necesita para saber qué se deja mover.
    "a9e4f27b0c15_add_plans.py",
    # `dishes.idea_id`: de qué idea salió el plato.
    "d6a2f84c19e3_dish_from_idea.py",
    # `dishes.kind` / `estimated`: tus sitios, platos de fuera (registro sin
    # huecos, fase 3).
    "e7b3c94a2f18_dish_kind_fuera.py",
    # `batches`: la olla pesada al cocinar (fase 5).
    "a3f8d51c7e20_add_batches.py",
    # `dishes.not_slots`: «Aquí no» (épica de cuatro comidas, fase 5).
    "c5d9a27e81f4_dish_not_slots.py",
    # `dishes.source_url` / `notes`, `estimated` / `source_text` por
    # ingrediente y el registro de intentos de importar recetas.
    "b8e1f3a6c920_recipe_import.py",
    # `dishes.notes` a 4.000 y `pending_json` (#530).
    "e3a7c1d95b48_recipes_in_full.py",
    # `dishes.cooking_json`: con qué se cocina, a cuánto y cuánto rato.
    "b4d6f1a83c27_dish_cooking.py",
)
TABLES = ("dishes", "dish_ingredients", "batches", "recipe_import_attempts")


def _migrated():
    def _cargar(filename):
        spec = importlib.util.spec_from_file_location(f"migration_{filename}", VERSIONS / filename)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    engine = create_engine("sqlite://")
    with engine.begin() as conn:
        # Sólo lo que la migración referencia; el resto del esquema no pinta.
        conn.execute(text("CREATE TABLE users (id INTEGER PRIMARY KEY)"))
        conn.execute(text("CREATE TABLE foods (id INTEGER PRIMARY KEY)"))
        conn.execute(text("CREATE TABLE log_entries (id INTEGER PRIMARY KEY)"))
        conn.execute(text("CREATE TABLE dish_ideas (id INTEGER PRIMARY KEY)"))
        context = MigrationContext.configure(conn)
        with Operations.context(context):
            for filename in (MIGRATION, *POSTERIORES):
                _cargar(filename).upgrade()
        inspector = inspect(conn)
        schema = {
            table: {c["name"]: c["nullable"] for c in inspector.get_columns(table)}
            for table in (*TABLES, "log_entries")
        }
    engine.dispose()
    return schema


def test_it_creates_both_tables():
    schema = _migrated()
    for table in TABLES:
        assert table in schema


def test_columns_match_the_models():
    schema = _migrated()
    for table in TABLES:
        assert set(schema[table]) == set(Base.metadata.tables[table].columns.keys())


def test_nullability_matches_the_models():
    schema = _migrated()
    for table in TABLES:
        model = {c.name: c.nullable for c in Base.metadata.tables[table].columns}
        assert schema[table] == model, table


def test_a_dish_always_says_how_it_is_weighed():
    schema = _migrated()
    assert schema["dishes"]["basis"] is False
    assert schema["dishes"]["user_id"] is False


def test_a_dish_always_says_if_it_is_a_place():
    """Todo plato que ya existía es de casa: `kind` y `estimated` no admiten
    «no lo sé», o un sitio podría colarse en una semana generada."""
    schema = _migrated()
    assert schema["dishes"]["kind"] is False
    assert schema["dishes"]["estimated"] is False


def test_an_entry_survives_losing_its_dish():
    schema = _migrated()
    assert schema["log_entries"]["dish_id"] is True
    columns = Base.metadata.tables["log_entries"].columns
    (fk,) = columns["dish_id"].foreign_keys
    assert fk.ondelete == "SET NULL"


def test_a_recipe_keeps_whole_steps_and_what_did_not_match():
    """#530. Nula en lo que ya hay: ningún plato viejo tiene nada sin casar."""
    assert _migrated()["dishes"]["pending_json"] is True
    assert Base.metadata.tables["dishes"].columns["notes"].type.length == 4000


def test_how_an_old_dish_is_cooked_is_unknown():
    assert _migrated()["dishes"]["cooking_json"] is True


def test_one_name_per_user():
    """La restricción que impide tener dos «Lentejas de mi madre»."""
    constraints = {
        c.name for c in Base.metadata.tables["dishes"].constraints if c.name is not None
    }
    assert "uq_dishes_user_name" in constraints


def test_the_chain_reaches_this_migration():
    spec = importlib.util.spec_from_file_location("migration_chain_dishes", VERSIONS / MIGRATION)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module.down_revision == "a7c2e84b1d59"
