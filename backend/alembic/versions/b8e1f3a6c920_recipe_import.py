"""importar recetas: fuente del plato, estimados por ingrediente y registro de intentos

Revision ID: b8e1f3a6c920
Revises: c6a2f9d4e183
Create Date: 2026-12-17

docs/importar-recetas.md. `dishes.source_url` (canónica) y `notes`;
`dish_ingredients.estimated` y `source_text`; la tabla `recipe_import_attempts`
que escribe `import_recipe` y cierra `save_dish`. Nada existente cambia: las
columnas nuevas son nulables o nacen en falso.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "b8e1f3a6c920"
down_revision = "c6a2f9d4e183"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("dishes", sa.Column("source_url", sa.String(2048), nullable=True))
    op.add_column("dishes", sa.Column("notes", sa.String(500), nullable=True))
    op.add_column(
        "dish_ingredients",
        sa.Column("estimated", sa.Boolean(), server_default=sa.false(), nullable=False),
    )
    op.add_column("dish_ingredients", sa.Column("source_text", sa.String(200), nullable=True))

    op.create_table(
        "recipe_import_attempts",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column(
            "user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("input_url", sa.String(2048), nullable=False),
        sa.Column("canonical_url", sa.String(2048), nullable=True),
        sa.Column("kind", sa.String(8), nullable=True),
        sa.Column("video_id", sa.String(16), nullable=True),
        sa.Column("steps_json", sa.Text(), nullable=False),
        sa.Column("description_len", sa.Integer(), nullable=True),
        sa.Column("has_ingredient_section", sa.Boolean(), nullable=True),
        sa.Column("links_found", sa.Integer(), nullable=False),
        sa.Column("links_tried", sa.Integer(), nullable=False),
        sa.Column("jsonld_found", sa.Integer(), nullable=False),
        sa.Column("result", sa.String(8), nullable=False),
        sa.Column("result_code", sa.String(32), nullable=True),
        sa.Column("first_preview_json", sa.Text(), nullable=True),
        sa.Column("saved", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("saved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "dish_id", sa.Integer(), sa.ForeignKey("dishes.id", ondelete="SET NULL"), nullable=True
        ),
        sa.Column("n_ingredients", sa.Integer(), nullable=True),
        sa.Column("n_estimated", sa.Integer(), nullable=True),
        sa.Column("n_from_source", sa.Integer(), nullable=True),
        sa.Column("n_unresolved_first_try", sa.Integer(), nullable=True),
        sa.Column("n_changed_by_user", sa.Integer(), nullable=True),
    )
    op.create_index(
        "ix_recipe_import_attempts_user_id", "recipe_import_attempts", ["user_id"]
    )
    op.create_index(
        "ix_recipe_import_attempts_created_at", "recipe_import_attempts", ["created_at"]
    )
    op.create_index(
        "ix_recipe_import_attempts_canonical_url", "recipe_import_attempts", ["canonical_url"]
    )


def downgrade() -> None:
    op.drop_index("ix_recipe_import_attempts_canonical_url", table_name="recipe_import_attempts")
    op.drop_index("ix_recipe_import_attempts_created_at", table_name="recipe_import_attempts")
    op.drop_index("ix_recipe_import_attempts_user_id", table_name="recipe_import_attempts")
    op.drop_table("recipe_import_attempts")
    with op.batch_alter_table("dish_ingredients") as batch:
        batch.drop_column("source_text")
        batch.drop_column("estimated")
    with op.batch_alter_table("dishes") as batch:
        batch.drop_column("notes")
        batch.drop_column("source_url")
