"""Alta de trabajadores desde Frappe: liga cada trabajador con su Employee de Frappe.

Un trabajador tiene un renglón por reloj (biometric_users), así que el id de Frappe se repite en
cada renglón de la misma persona; por eso el índice no es único.

Revision ID: 0030_frappe_empleado_id
Revises: 0029_evento_cierre
"""
from typing import Sequence, Union

from alembic import op

revision: str = "0030_frappe_empleado_id"
down_revision: Union[str, None] = "0029_evento_cierre"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("ALTER TABLE biometric_users ADD COLUMN frappe_employee_id varchar(140) NULL")
    op.execute("CREATE INDEX ix_biometric_users_frappe_employee_id ON biometric_users (frappe_employee_id)")


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_biometric_users_frappe_employee_id")
    op.execute("ALTER TABLE biometric_users DROP COLUMN IF EXISTS frappe_employee_id")
