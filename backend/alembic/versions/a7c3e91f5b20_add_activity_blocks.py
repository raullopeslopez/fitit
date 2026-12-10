"""activity: summary blocks on workouts, change log, workout source

Revision ID: a7c3e91f5b20
Revises: e5b9d3a7c418
Create Date: 2026-12-10

Actividad física resumida (#428, docs/actividad.md). Aditiva y sin backfill:

- `activity_blocks`: tramos de una sesión contados en resumen («15 min andando a
  5–5,5 km/h»), colgados de `workouts` como las series. Ninguna fila nueva para
  el histórico: un entreno de antes no gana una duración que nadie dijo.
- `activity_changes`: el rastro de altas, correcciones y retiradas.
- `workouts.source`: por dónde entró ('chat'). NULL en todo el histórico, que
  es «no consta», no 'app'.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "a7c3e91f5b20"
down_revision = "e5b9d3a7c418"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("workouts") as batch:
        batch.add_column(sa.Column("source", sa.String(8), nullable=True))

    op.create_table(
        "activity_blocks",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "workout_id",
            sa.Integer(),
            sa.ForeignKey("workouts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("label", sa.String(80), nullable=True),
        sa.Column("duration_min_s", sa.Integer(), nullable=False),
        sa.Column("duration_max_s", sa.Integer(), nullable=False),
        sa.Column("duration_exact", sa.Boolean(), nullable=False),
        sa.Column("speed_min_kmh", sa.Float(), nullable=True),
        sa.Column("speed_max_kmh", sa.Float(), nullable=True),
        sa.Column("distance_km", sa.Float(), nullable=True),
        sa.Column("incline_pct", sa.Float(), nullable=True),
        sa.Column("intensity", sa.String(10), nullable=True),
        sa.Column("in_step_count", sa.Boolean(), nullable=True),
        sa.Column("note", sa.String(200), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint(
            "kind IN ('strength', 'walk', 'run', 'cardio')", name="ck_activity_blocks_kind"
        ),
        sa.CheckConstraint(
            "duration_min_s > 0 AND duration_max_s >= duration_min_s",
            name="ck_activity_blocks_duration",
        ),
        sa.CheckConstraint(
            "(speed_min_kmh IS NULL) = (speed_max_kmh IS NULL)",
            name="ck_activity_blocks_speed_pair",
        ),
    )
    op.create_index("ix_activity_blocks_workout_id", "activity_blocks", ["workout_id"])

    op.create_table(
        "activity_changes",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "workout_id",
            sa.Integer(),
            sa.ForeignKey("workouts.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("action", sa.String(12), nullable=False),
        sa.Column("channel", sa.String(8), nullable=False),
        sa.Column(
            "mcp_operation_id",
            sa.Integer(),
            sa.ForeignKey("mcp_operations.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("before", sa.Text(), nullable=True),
        sa.Column("after", sa.Text(), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    )
    op.create_index("ix_activity_changes_user_id", "activity_changes", ["user_id"])
    op.create_index("ix_activity_changes_workout_id", "activity_changes", ["workout_id"])


def downgrade() -> None:
    op.drop_index("ix_activity_changes_workout_id", table_name="activity_changes")
    op.drop_index("ix_activity_changes_user_id", table_name="activity_changes")
    op.drop_table("activity_changes")
    op.drop_index("ix_activity_blocks_workout_id", table_name="activity_blocks")
    op.drop_table("activity_blocks")
    with op.batch_alter_table("workouts") as batch:
        batch.drop_column("source")
