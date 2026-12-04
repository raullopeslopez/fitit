"""foods: provisional foods a chat created, with their source

Revision ID: c5e1a9d7f342
Revises: a7c4e9f2b318
Create Date: 2026-12-04
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "c5e1a9d7f342"
down_revision: str | None = "a7c4e9f2b318"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("foods") as batch:
        batch.add_column(
            sa.Column("needs_review", sa.Boolean(), nullable=False, server_default=sa.false())
        )
        batch.add_column(sa.Column("source_note", sa.String(300), nullable=True))
        batch.add_column(sa.Column("mcp_operation_id", sa.Integer(), nullable=True))
        batch.create_foreign_key(
            "fk_foods_mcp_operation_id",
            "mcp_operations",
            ["mcp_operation_id"],
            ["id"],
            ondelete="SET NULL",
        )


def downgrade() -> None:
    with op.batch_alter_table("foods") as batch:
        batch.drop_constraint("fk_foods_mcp_operation_id", type_="foreignkey")
        batch.drop_column("mcp_operation_id")
        batch.drop_column("source_note")
        batch.drop_column("needs_review")
