"""log_entries.measure_size: the size of one entry counted in its measure

#475 (docs/rediseno.md §5). The edit sheet counts an entry in its own measure
and lets it be a bit smaller or bigger just this once ('small' | 'large',
`nutrition.TALLAS`). Nullable with no backfill: NULL is the normal size, the one
every existing entry already had.

Revision ID: d7a3f9c2e516
Revises: b3e8f1a2c947
Create Date: 2026-12-12
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "d7a3f9c2e516"
down_revision = "b3e8f1a2c947"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("log_entries") as batch:
        batch.add_column(sa.Column("measure_size", sa.String(8), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("log_entries") as batch:
        batch.drop_column("measure_size")
