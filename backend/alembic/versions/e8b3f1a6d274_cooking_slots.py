"""pautas and plans: a meal without a dish is a cooking slot (hueco de cocina)

The plan's meal keeps its part of the day, frozen like the grams of a dish
(`reserved_json`), until a dish fills it.

Revision ID: e8b3f1a6d274
Revises: d4e7a2c9b150
Create Date: 2026-12-06
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "e8b3f1a6d274"
down_revision: str | None = "d4e7a2c9b150"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("pauta_entries") as batch:
        batch.alter_column("dish_id", existing_type=sa.Integer(), nullable=True)
    with op.batch_alter_table("plan_entries") as batch:
        batch.alter_column("dish_id", existing_type=sa.Integer(), nullable=True)
        batch.add_column(sa.Column("reserved_json", sa.Text(), nullable=True))


def downgrade() -> None:
    # Un hueco sin rellenar no tiene plato que devolverle: se quita del plan.
    op.execute("DELETE FROM plan_entries WHERE dish_id IS NULL")
    op.execute("DELETE FROM pauta_entries WHERE dish_id IS NULL")
    with op.batch_alter_table("plan_entries") as batch:
        batch.drop_column("reserved_json")
        batch.alter_column("dish_id", existing_type=sa.Integer(), nullable=False)
    with op.batch_alter_table("pauta_entries") as batch:
        batch.alter_column("dish_id", existing_type=sa.Integer(), nullable=False)
