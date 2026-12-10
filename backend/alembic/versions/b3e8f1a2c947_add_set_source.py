"""sets: source ('chat' para las series que apunta el MCP)

Revision ID: b3e8f1a2c947
Revises: a7c3e91f5b20
Create Date: 2026-12-10

Series estructuradas desde el chat (#441). Aditiva y sin backfill: el histórico
queda en NULL, que es «no consta», no 'app'.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "b3e8f1a2c947"
down_revision = "a7c3e91f5b20"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("sets") as batch:
        batch.add_column(sa.Column("source", sa.String(8), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("sets") as batch:
        batch.drop_column("source")
