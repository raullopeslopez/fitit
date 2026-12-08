"""foods: product identity (manufacturer, retailer, variant, state)

Revision ID: a6c3e8d1f925
Revises: b9d2e6f1a487
Create Date: 2026-12-08

El contrato de identidad de producto (docs/identidad-producto.md). Cuatro
columnas, todas nulas: NULL es «nadie lo ha dicho», nunca «no tiene». Ninguna
se rellena aquí: lo que ya hay no gana una identidad que nadie le dio, y lo que
se puede deducir (el súper de una marca blanca, el estado por el nombre) se
deduce al leer, marcado como deducido.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "a6c3e8d1f925"
down_revision: str | None = "b9d2e6f1a487"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("foods") as batch:
        batch.add_column(sa.Column("manufacturer", sa.String(120), nullable=True))
        batch.add_column(sa.Column("retailer", sa.String(60), nullable=True))
        batch.add_column(sa.Column("retailer_folded", sa.String(60), nullable=True))
        batch.add_column(sa.Column("variant", sa.String(120), nullable=True))
        batch.add_column(sa.Column("state", sa.String(12), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("foods") as batch:
        batch.drop_column("state")
        batch.drop_column("variant")
        batch.drop_column("retailer_folded")
        batch.drop_column("retailer")
        batch.drop_column("manufacturer")
