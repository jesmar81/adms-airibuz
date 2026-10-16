"""create vacation_initial_balances table

Revision ID: 0014_vacation_initial_balances
Revises: 0013_vacation_breakdown
Create Date: 2026-10-16 14:15:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "0014_vacation_initial_balances"
down_revision: Union[str, None] = "0013_vacation_breakdown"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    tables = inspector.get_table_names()

    if "vacation_initial_balances" not in tables:
        op.create_table(
            "vacation_initial_balances",
            sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
            sa.Column(
                "biometric_user_id",
                postgresql.UUID(as_uuid=True),
                sa.ForeignKey("biometric_users.id", ondelete="CASCADE"),
                nullable=False,
                unique=True,
                index=True,
            ),
            sa.Column("dias_saldo_inicial", sa.Numeric(6, 2), nullable=False),
            sa.Column("dias_disfrutados_previos", sa.Numeric(6, 2), server_default="0", nullable=False),
            sa.Column("dias_extra", sa.Numeric(6, 2), server_default="0", nullable=False),
            sa.Column("fecha_corte", sa.Date(), nullable=False),
            sa.Column("notas", sa.Text(), nullable=True),
            sa.Column("registrado_por", sa.String(length=100), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        )


def downgrade() -> None:
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    tables = inspector.get_table_names()

    if "vacation_initial_balances" in tables:
        op.drop_table("vacation_initial_balances")
