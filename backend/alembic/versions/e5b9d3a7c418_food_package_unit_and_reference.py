"""food_packages: declared unit weight and verifiable reference

Revision ID: e5b9d3a7c418
Revises: c2f5a8e1d374
Create Date: 2026-12-09

El chat enriquece los formatos de un alimento que ya tienes (#417,
docs/formatos-comerciales.md §8). Dos columnas, las dos nulas: `unit_grams`, el
peso de una unidad **declarado** por la etiqueta o la ficha (no el medio que sale
de dividir el envase entre sus unidades, que se calcula y no se guarda), y
`reference`, dónde se leyó el formato (la URL de la ficha, «etiqueta de la
bolsa»), para poder comprobarlo. No se rellena nada.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "e5b9d3a7c418"
down_revision = "c2f5a8e1d374"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("food_packages") as batch:
        batch.add_column(sa.Column("unit_grams", sa.Float(), nullable=True))
        batch.add_column(sa.Column("reference", sa.String(300), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("food_packages") as batch:
        batch.drop_column("reference")
        batch.drop_column("unit_grams")
