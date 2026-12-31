"""dishes.cooking_json: con qué se cocina, a cuánto y cuánto rato

Una lista de pasadas («Air fryer», «180 °C», «12 min»), en orden. Nula: de lo que
ya hay guardado no se sabe, y no se adivina.

Revision ID: b4d6f1a83c27
Revises: e3a7c1d95b48
Create Date: 2026-12-31
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "b4d6f1a83c27"
down_revision = "e3a7c1d95b48"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("dishes") as batch:
        batch.add_column(sa.Column("cooking_json", sa.Text(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("dishes") as batch:
        batch.drop_column("cooking_json")
