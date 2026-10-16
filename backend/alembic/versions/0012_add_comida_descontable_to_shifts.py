"""add comida_descontable to shifts (AUD-006)

Revision ID: 0012_comida_descontable
Revises: 0011_replacement_permits
Create Date: 2026-10-16 12:12:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa


revision: str = "0012_comida_descontable"
down_revision: Union[str, None] = "0011_replacement_permits"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "shifts",
        sa.Column(
            "comida_descontable",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("true"),
        ),
    )


def downgrade() -> None:
    op.drop_column("shifts", "comida_descontable")
