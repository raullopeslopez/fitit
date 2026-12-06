"""users: the notes a chat keeps about you (la ficha)

Revision ID: d4e7a2c9b150
Revises: c5e1a9d7f342
Create Date: 2026-12-06
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "d4e7a2c9b150"
down_revision: str | None = "c5e1a9d7f342"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("users") as batch:
        batch.add_column(sa.Column("profile_notes", sa.Text(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("users") as batch:
        batch.drop_column("profile_notes")
