"""log_entries: how the grams were weighed (raw/cooked) and the millilitres said

#414 (docs/cocina.md). Adds `log_entries.weight_basis` ('raw' | 'cooked') and
`log_entries.volume_ml`, both nullable and with no backfill: no existing row
recorded either, and NULL is "nobody said", never "raw" or "not a volume".

The preparation state belongs to the entry, not to the food: the product's own
raw/cooked state is #409's.

Revision ID: fd1089ffe2ad
Revises: 664353ef9239
Create Date: 2026-12-08
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "fd1089ffe2ad"
down_revision: str | None = "664353ef9239"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("log_entries") as batch:
        batch.add_column(sa.Column("weight_basis", sa.String(8), nullable=True))
        batch.add_column(sa.Column("volume_ml", sa.Float(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("log_entries") as batch:
        batch.drop_column("volume_ml")
        batch.drop_column("weight_basis")
