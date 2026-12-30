"""workouts.stated_seconds: lo que duró un entreno, dicho por ti (#519)

Un entreno apuntado después no se puede medir por sus series: su hora es la de
escribirlo. Nula y sin rellenar: del histórico nadie dijo cuánto duró, y se sigue
midiendo como hasta ahora.

Revision ID: c5b8e2f94a17
Revises: a9d4e7b2c615
Create Date: 2026-12-25
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "c5b8e2f94a17"
down_revision = "a9d4e7b2c615"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("workouts", sa.Column("stated_seconds", sa.Integer(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("workouts") as batch:
        batch.drop_column("stated_seconds")
