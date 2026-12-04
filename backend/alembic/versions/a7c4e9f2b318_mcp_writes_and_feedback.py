"""mcp: grants per client, idempotent operations and feedback

Revision ID: a7c4e9f2b318
Revises: e3b7c91d4a26
Create Date: 2026-12-04
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "a7c4e9f2b318"
down_revision: str | None = "e3b7c91d4a26"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "mcp_grants",
        sa.Column("issuer", sa.String(255), nullable=False),
        sa.Column("subject", sa.String(255), nullable=False),
        sa.Column("client_id", sa.String(255), nullable=False),
        sa.Column("access", sa.String(8), nullable=False),
        sa.Column("granted_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("access IN ('read', 'write')", name="ck_mcp_grants_access"),
        sa.PrimaryKeyConstraint("issuer", "subject", "client_id"),
        sa.ForeignKeyConstraint(
            ["issuer", "subject"],
            ["external_identities.issuer", "external_identities.subject"],
            ondelete="CASCADE",
        ),
    )
    op.create_table(
        "mcp_operations",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("client_id", sa.String(255), nullable=False),
        sa.Column("tool", sa.String(32), nullable=False),
        sa.Column("request_id", sa.String(64), nullable=False),
        sa.Column("request_hash", sa.String(64), nullable=False),
        sa.Column("result_json", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("user_id", "client_id", "tool", "request_id"),
    )
    with op.batch_alter_table("log_entries") as batch:
        batch.add_column(sa.Column("mcp_operation_id", sa.Integer(), nullable=True))
        batch.create_foreign_key(
            "fk_log_entries_mcp_operation_id",
            "mcp_operations",
            ["mcp_operation_id"],
            ["id"],
            ondelete="SET NULL",
        )
        batch.create_index("ix_log_entries_mcp_operation_id", ["mcp_operation_id"])
    op.create_table(
        "mcp_feedback",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("client_id", sa.String(255), nullable=False),
        sa.Column("kind", sa.String(8), nullable=False),
        sa.Column("tool", sa.String(32), nullable=False),
        sa.Column("intent", sa.String(200), nullable=False),
        sa.Column("detail", sa.String(500), nullable=True),
        sa.Column("example", sa.String(300), nullable=True),
        sa.Column("fingerprint", sa.String(64), nullable=False),
        sa.Column("occurrences", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(12), nullable=False),
        sa.Column("resolution", sa.Text(), nullable=True),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_mcp_feedback_user_id", "mcp_feedback", ["user_id"])
    open_incident = sa.text("status IN ('new', 'accepted')")
    op.create_index(
        "uq_mcp_feedback_open_incident",
        "mcp_feedback",
        ["user_id", "fingerprint"],
        unique=True,
        postgresql_where=open_incident,
        sqlite_where=open_incident,
    )


def downgrade() -> None:
    op.drop_table("mcp_feedback")
    with op.batch_alter_table("log_entries") as batch:
        batch.drop_index("ix_log_entries_mcp_operation_id")
        batch.drop_constraint("fk_log_entries_mcp_operation_id", type_="foreignkey")
        batch.drop_column("mcp_operation_id")
    op.drop_table("mcp_operations")
    op.drop_table("mcp_grants")
