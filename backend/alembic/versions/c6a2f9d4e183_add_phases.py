"""phases: fases con nombre, inicio e historial (#477)

Revision ID: c6a2f9d4e183
Revises: b3e8f1a2c947
Create Date: 2026-12-12

Crea `phases`. Quien ya tiene objetivo (`users.goal`) recibe su fase actual,
que empieza cuando arrancó su plan o, sin plan, el día que se dio de alta: es
el único inicio que la base sabe. Se corrige desde Tú moviendo el inicio de la
misma fase. No se le inventan fases anteriores.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "c6a2f9d4e183"
down_revision = "b3e8f1a2c947"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "phases",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("kind", sa.String(12), nullable=False),
        sa.Column("started_on", sa.Date(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.UniqueConstraint("user_id", "started_on", name="uq_phases_user_start"),
    )
    op.create_index("ix_phases_user_id", "phases", ["user_id"])
    op.execute(
        """
        INSERT INTO phases (user_id, kind, started_on)
        SELECT id, goal, COALESCE(plan_started_on, DATE(created_at))
        FROM users
        WHERE goal IN ('cut', 'maintain', 'gain')
        """
    )


def downgrade() -> None:
    op.drop_index("ix_phases_user_id", table_name="phases")
    op.drop_table("phases")
