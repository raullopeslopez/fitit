"""foods: commercial formats (food_packages) and package_basis

Revision ID: c2f5a8e1d374
Revises: a6c3e8d1f925
Create Date: 2026-12-08

Formatos comerciales (#413, docs/formatos-comerciales.md): una tabla con los
formatos con que se vende un alimento —neto en masa o volumen, escurrido,
unidades, fuente y confirmación— y `foods.package_basis`, a qué peso se
refieren sus cifras por 100 g. Todo nulo. No se rellena nada: el envase de antes
(`foods.package_grams`) se sigue leyendo como un formato neto sin fuente
(`app/packages.formats_of`), así que nada gana un origen que nadie le dio.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "c2f5a8e1d374"
down_revision = "a6c3e8d1f925"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "food_packages",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "food_id",
            sa.Integer(),
            sa.ForeignKey("foods.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("label", sa.String(40), nullable=True),
        sa.Column("net_quantity", sa.Float(), nullable=True),
        sa.Column("net_unit", sa.String(2), nullable=True),
        sa.Column("drained_grams", sa.Float(), nullable=True),
        sa.Column("units", sa.Integer(), nullable=True),
        sa.Column("source", sa.String(16), nullable=True),
        sa.Column("confirmed", sa.Boolean(), nullable=True),
    )
    op.create_index("ix_food_packages_food_id", "food_packages", ["food_id"])
    with op.batch_alter_table("foods") as batch:
        batch.add_column(sa.Column("package_basis", sa.String(8), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("foods") as batch:
        batch.drop_column("package_basis")
    op.drop_index("ix_food_packages_food_id", table_name="food_packages")
    op.drop_table("food_packages")
