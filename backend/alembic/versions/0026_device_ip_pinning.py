"""IP fija por reloj: un reloj autorizado solo se acepta desde su IP.

El número de serie viaja en texto plano (cualquiera puede escribirlo). Amarrar cada reloj autorizado a
su IP fija (reservada en el router) impide que otro equipo de la red se haga pasar por él.

- devices.ip_permitida: IP desde la que se acepta el reloj (NULL = sin amarre).
- devices.rechazos_ip / ultimo_rechazo_ip / ultimo_rechazo_at: intentos con su SN desde otra IP.
- Se amarra a su IP actual cada reloj ya autorizado que se vio desde una IP de la red (no de Docker).

Revision ID: 0026_device_ip_pinning
Revises: 0025_least_privilege_app_role
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0026_device_ip_pinning"
down_revision: Union[str, None] = "0025_least_privilege_app_role"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("devices", sa.Column("ip_permitida", sa.String(45), nullable=True))
    op.add_column("devices", sa.Column("rechazos_ip", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("devices", sa.Column("ultimo_rechazo_ip", sa.String(45), nullable=True))
    op.add_column("devices", sa.Column("ultimo_rechazo_at", sa.DateTime(timezone=True), nullable=True))
    op.execute(
        "UPDATE devices SET ip_permitida = ip_address "
        "WHERE authorization_status = 'authorized' AND ip_address IS NOT NULL "
        "AND ip_address NOT LIKE '172.%' AND ip_address NOT LIKE '127.%'"
    )


def downgrade() -> None:
    for c in ("ultimo_rechazo_at", "ultimo_rechazo_ip", "rechazos_ip", "ip_permitida"):
        op.drop_column("devices", c)
