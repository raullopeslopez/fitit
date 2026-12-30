"""log_entries.group_id, group_name, group_servings: un plato, una fila (#503)

Las tomas de un mismo plato apuntado llevan el mismo `group_id`, y cada una
repite el nombre del plato y las raciones apuntadas. Congeladas como las
macros: renombrar el plato en Tus platos no reescribe lo que apuntaste. Nulas
y sin rellenar: lo anterior no se sabe qué iba junto (lo de Tus platos se
agrupa al leer por `dish_id`, con el nombre de hoy y sin raciones).

Revision ID: a9d4e7b2c615
Revises: f2c7d84a1b53
Create Date: 2026-12-19
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "a9d4e7b2c615"
down_revision = "f2c7d84a1b53"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("log_entries") as batch:
        batch.add_column(sa.Column("group_id", sa.String(32), nullable=True))
        batch.add_column(sa.Column("group_name", sa.String(160), nullable=True))
        batch.add_column(sa.Column("group_servings", sa.Float(), nullable=True))
    op.create_index("ix_log_entries_group_id", "log_entries", ["group_id"])


def downgrade() -> None:
    op.drop_index("ix_log_entries_group_id", table_name="log_entries")
    with op.batch_alter_table("log_entries") as batch:
        batch.drop_column("group_servings")
        batch.drop_column("group_name")
        batch.drop_column("group_id")
