"""foods: provenance of the figures (basis, verified_at/by) and food_changes

Revision ID: b4d7e2a9c613
Revises: fd1089ffe2ad
Create Date: 2026-12-08

La trazabilidad de las cifras de un alimento (docs/trazabilidad-catalogo.md, #412).
Tres columnas nulas en `foods` y una tabla de historial. Nada se rellena aquí: un
alimento de antes no gana una fecha de verificación que nadie le dio, y se lee
como «no se sabe», nunca como verificado. Lo que se puede decir sin inventar (que
CIQUAL es por 100 g, la referencia de una fila del catálogo) se dice al leer.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "b4d7e2a9c613"
down_revision = "fd1089ffe2ad"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("foods") as batch:
        batch.add_column(sa.Column("nutrient_basis", sa.String(8), nullable=True))
        batch.add_column(sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True))
        batch.add_column(sa.Column("verified_by", sa.String(8), nullable=True))

    op.create_table(
        "food_changes",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "food_id",
            sa.Integer(),
            sa.ForeignKey("foods.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("action", sa.String(12), nullable=False),
        sa.Column("channel", sa.String(8), nullable=False),
        sa.Column(
            "mcp_operation_id",
            sa.Integer(),
            sa.ForeignKey("mcp_operations.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("changes", sa.Text(), nullable=False),
        sa.Column("source_note", sa.String(300), nullable=True),
        sa.Column("source_kind", sa.String(16), nullable=True),
        sa.Column("redone_entries", sa.Integer(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )
    op.create_index("ix_food_changes_food_id", "food_changes", ["food_id"])


def downgrade() -> None:
    op.drop_index("ix_food_changes_food_id", table_name="food_changes")
    op.drop_table("food_changes")
    with op.batch_alter_table("foods") as batch:
        batch.drop_column("verified_by")
        batch.drop_column("verified_at")
        batch.drop_column("nutrient_basis")
