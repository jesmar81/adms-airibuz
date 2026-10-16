"""add mexico employee fields to biometric_users

Revision ID: 0002_mexico_fields
Revises: 0001_initial
Create Date: 2026-09-21 12:40:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa


revision: str = "0002_mexico_fields"
down_revision: Union[str, None] = "0001_initial"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("biometric_users", sa.Column("numero_trabajador", sa.String(50), nullable=True))
    op.add_column("biometric_users", sa.Column("nombres", sa.String(100), nullable=True))
    op.add_column("biometric_users", sa.Column("apellido_paterno", sa.String(100), nullable=True))
    op.add_column("biometric_users", sa.Column("apellido_materno", sa.String(100), nullable=True))
    op.add_column("biometric_users", sa.Column("curp", sa.String(18), nullable=True))
    op.add_column("biometric_users", sa.Column("rfc", sa.String(13), nullable=True))
    op.add_column("biometric_users", sa.Column("nss_imss", sa.String(11), nullable=True))
    op.add_column("biometric_users", sa.Column("fecha_nacimiento", sa.Date(), nullable=True))
    op.add_column("biometric_users", sa.Column("fecha_alta", sa.Date(), nullable=True))
    op.add_column("biometric_users", sa.Column("fecha_baja", sa.Date(), nullable=True))
    op.add_column("biometric_users", sa.Column("motivo_baja", sa.Integer(), nullable=True))
    op.add_column("biometric_users", sa.Column("direccion_calle", sa.String(200), nullable=True))
    op.add_column("biometric_users", sa.Column("colonia", sa.String(100), nullable=True))
    op.add_column("biometric_users", sa.Column("codigo_postal", sa.String(10), nullable=True))
    op.add_column("biometric_users", sa.Column("municipio_alcaldia", sa.String(100), nullable=True))
    op.add_column("biometric_users", sa.Column("estado", sa.String(50), nullable=True))
    op.add_column("biometric_users", sa.Column("salario_diario", sa.Numeric(10, 2), nullable=True))
    op.add_column("biometric_users", sa.Column("salario_diario_cotizacion", sa.Numeric(10, 2), nullable=True))
    op.add_column("biometric_users", sa.Column("fecha_ultimo_cambio_salario", sa.Date(), nullable=True))

    op.create_index("ix_biometric_users_numero_trabajador", "biometric_users", ["numero_trabajador"])
    op.create_index("ix_biometric_users_curp", "biometric_users", ["curp"])
    op.create_index("ix_biometric_users_rfc", "biometric_users", ["rfc"])
    op.create_index("ix_biometric_users_nss_imss", "biometric_users", ["nss_imss"])


def downgrade() -> None:
    op.drop_index("ix_biometric_users_nss_imss", table_name="biometric_users")
    op.drop_index("ix_biometric_users_rfc", table_name="biometric_users")
    op.drop_index("ix_biometric_users_curp", table_name="biometric_users")
    op.drop_index("ix_biometric_users_numero_trabajador", table_name="biometric_users")

    op.drop_column("biometric_users", "fecha_ultimo_cambio_salario")
    op.drop_column("biometric_users", "salario_diario_cotizacion")
    op.drop_column("biometric_users", "salario_diario")
    op.drop_column("biometric_users", "estado")
    op.drop_column("biometric_users", "municipio_alcaldia")
    op.drop_column("biometric_users", "codigo_postal")
    op.drop_column("biometric_users", "colonia")
    op.drop_column("biometric_users", "direccion_calle")
    op.drop_column("biometric_users", "motivo_baja")
    op.drop_column("biometric_users", "fecha_baja")
    op.drop_column("biometric_users", "fecha_alta")
    op.drop_column("biometric_users", "fecha_nacimiento")
    op.drop_column("biometric_users", "nss_imss")
    op.drop_column("biometric_users", "rfc")
    op.drop_column("biometric_users", "curp")
    op.drop_column("biometric_users", "apellido_materno")
    op.drop_column("biometric_users", "apellido_paterno")
    op.drop_column("biometric_users", "nombres")
    op.drop_column("biometric_users", "numero_trabajador")
