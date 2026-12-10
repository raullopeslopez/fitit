"""portions and log_entries: where an amount came from, and whether it is an estimate

#411. Adds `portions.provenance` / `portions.confirmed` and
`log_entries.quantity_source` / `log_entries.quantity_estimated`, all nullable:
NULL is "nobody recorded it", never "certain" (docs/cantidades.md).

The backfill is conservative. It only writes what the existing rows already
say, and only towards *less* certainty:

- An entry already marked `entry_source = 'estimated'` was an estimate (a chat,
  a model, a meal out): `quantity_source = 'estimated'`, `quantity_estimated =
  true`. Every other entry stays NULL/NULL: its origin was never written down.
- A personal portion (`user_id` set) whose label is not «unidad» could only be
  written by the MCP (`_keep_measure`, from #394): the app's only writer of
  personal portions is the voice sheet, and it only asks for «unidad». Those
  were the chat's `measure_grams` estimates: `provenance = 'estimated'`,
  `confirmed = false`. A personal «unidad» could come from either, so it stays
  unknown; so do the food's own portions.

Revision ID: 664353ef9239
Revises: b9d2e6f1a487
Create Date: 2026-12-08
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "664353ef9239"
down_revision: str | None = "b9d2e6f1a487"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("portions") as batch:
        batch.add_column(sa.Column("provenance", sa.String(16), nullable=True))
        batch.add_column(sa.Column("confirmed", sa.Boolean(), nullable=True))
    with op.batch_alter_table("log_entries") as batch:
        batch.add_column(sa.Column("quantity_source", sa.String(16), nullable=True))
        batch.add_column(sa.Column("quantity_estimated", sa.Boolean(), nullable=True))

    op.execute(
        sa.text(
            "UPDATE log_entries SET quantity_source = 'estimated', quantity_estimated = :yes "
            "WHERE entry_source = 'estimated'"
        ).bindparams(yes=True)
    )
    op.execute(
        sa.text(
            "UPDATE portions SET provenance = 'estimated', confirmed = :no "
            "WHERE user_id IS NOT NULL AND lower(trim(label)) <> 'unidad'"
        ).bindparams(no=False)
    )


def downgrade() -> None:
    with op.batch_alter_table("log_entries") as batch:
        batch.drop_column("quantity_estimated")
        batch.drop_column("quantity_source")
    with op.batch_alter_table("portions") as batch:
        batch.drop_column("confirmed")
        batch.drop_column("provenance")
