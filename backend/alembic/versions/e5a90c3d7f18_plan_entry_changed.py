"""add plan_entries.changed_json

Revision ID: e5a90c3d7f18
Revises: d7b1f4e92a63
Create Date: 2027-01-02 12:00:00.000000

Lo que has cambiado de una comida del plan (#563): su nombre y sus líneas, con
alimento y gramos. Anulable y sin backfill: `NULL` es «como la puso el plan»,
que es lo que son todas las de antes.
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "e5a90c3d7f18"
down_revision: str | None = "d7b1f4e92a63"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("plan_entries", sa.Column("changed_json", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("plan_entries", "changed_json")
