"""foods: what kind of source gave the figures

Revision ID: b9d2e6f1a487
Revises: e8b3f1a6d274
Create Date: 2026-12-06
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "b9d2e6f1a487"
down_revision: str | None = "e8b3f1a6d274"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("foods") as batch:
        batch.add_column(sa.Column("source_kind", sa.String(16), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("foods") as batch:
        batch.drop_column("source_kind")
