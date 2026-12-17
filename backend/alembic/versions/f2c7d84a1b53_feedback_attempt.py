"""mcp_feedback.attempt_id: una nota sobre una importación apunta a su traza

Revision ID: f2c7d84a1b53
Revises: b8e1f3a6c920
Create Date: 2026-12-17

Aparte de `b8e1f3a6c920` para que `test_mcp_migration.py` pueda construir
`mcp_feedback` sin la tabla de platos.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "f2c7d84a1b53"
down_revision = "b8e1f3a6c920"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("mcp_feedback", sa.Column("attempt_id", sa.String(32), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("mcp_feedback") as batch:
        batch.drop_column("attempt_id")
