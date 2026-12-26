"""dishes: los pasos enteros y lo que Fitit no reconoce (#530)

`notes` pasa de 500 a 4.000 letras: 500 dan para un resumen, no para cocinar.
`pending_json` guarda los ingredientes que no casaron con ningún alimento, para
que la receta se guarde igual y su total sea «—» hasta resolverlos. Nula: nada
de lo que ya hay tiene ninguno.

Revision ID: e3a7c1d95b48
Revises: c5b8e2f94a17
Create Date: 2026-12-26
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "e3a7c1d95b48"
down_revision = "c5b8e2f94a17"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("dishes") as batch:
        batch.alter_column("notes", existing_type=sa.String(500), type_=sa.String(4000), existing_nullable=True)
        batch.add_column(sa.Column("pending_json", sa.Text(), nullable=True))


def downgrade() -> None:
    # Volver a 500 cortaría pasos escritos: la columna se queda ancha, que al
    # código de antes le da igual.
    with op.batch_alter_table("dishes") as batch:
        batch.drop_column("pending_json")
