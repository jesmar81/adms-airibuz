"""una sola unidad (minutos) y una sola captura de horario (por día)

- Turnos: el horario (entrada, salida, comida, descanso) vive SOLO en shift_day_schedules.
  Se materializan los días de los turnos que aún usaban el horario general y se eliminan
  las columnas de comida/picnic/pausas del turno. hora_entrada/hora_salida/dias_laborales
  del turno quedan como resumen sincronizado automáticamente.
- Resúmenes diarios: todo en minutos enteros. Se eliminan las horas decimales redondeadas,
  los segundos y los "días pagaderos" (duplicaban el descuento de tiempo no laborado).
- Tiempo extra: minutos detectados/autorizados en lugar de horas decimales.
- Se elimina la tabla sin uso shift_break_configs y la columna pausa_id de excepciones.

Revision ID: 0022_minutes_only
Revises: 0021_prenomina_workflow
Create Date: 2026-12-15 21:20:00.000000
"""
from typing import Sequence, Union

from alembic import op

revision: str = "0022_minutes_only"
down_revision: Union[str, None] = "0021_prenomina_workflow"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _run(sql: str) -> None:
    for stmt in sql.split(";;"):
        if stmt.strip():
            op.execute(stmt)


def upgrade() -> None:
    # 1. Horario por día para todos los turnos que aún no lo tienen
    _run(
        """
        INSERT INTO shift_day_schedules (
            id, shift_id, dia_semana, hora_entrada, hora_salida,
            hora_inicio_comida, hora_fin_comida, minutos_comida, comida_descontable,
            hora_inicio_descanso, hora_fin_descanso, minutos_descanso, descanso_descontable,
            created_at, updated_at)
        SELECT gen_random_uuid(), s.id, d.dia::int, s.hora_entrada, s.hora_salida,
               s.hora_inicio_comida, s.hora_fin_comida, coalesce(s.minutos_comida, 0), coalesce(s.comida_descontable, true),
               s.hora_inicio_picnic, s.hora_fin_picnic,
               CASE WHEN s.hora_inicio_picnic IS NOT NULL OR coalesce(s.picnic_descontable, false)
                    THEN coalesce(s.minutos_picnic, 0) ELSE 0 END,
               coalesce(s.picnic_descontable, false),
               now(), now()
        FROM shifts s
        CROSS JOIN LATERAL jsonb_array_elements_text(coalesce(s.dias_laborales, '[1,2,3,4,5]'::jsonb)) AS d(dia)
        WHERE NOT EXISTS (SELECT 1 FROM shift_day_schedules x WHERE x.shift_id = s.id)
        ON CONFLICT (shift_id, dia_semana) DO NOTHING
        """
    )
    _run(
        """
        ALTER TABLE shifts
            DROP COLUMN IF EXISTS hora_inicio_comida,
            DROP COLUMN IF EXISTS hora_fin_comida,
            DROP COLUMN IF EXISTS minutos_comida,
            DROP COLUMN IF EXISTS comida_descontable,
            DROP COLUMN IF EXISTS hora_inicio_picnic,
            DROP COLUMN IF EXISTS hora_fin_picnic,
            DROP COLUMN IF EXISTS minutos_picnic,
            DROP COLUMN IF EXISTS picnic_descontable,
            DROP COLUMN IF EXISTS pausas_adicionales;;
        DROP TABLE IF EXISTS shift_break_configs;;
        ALTER TABLE break_schedule_overrides DROP COLUMN IF EXISTS pausa_id;;
        UPDATE break_schedule_overrides SET tipo = 'descanso' WHERE tipo = 'picnic'
        """
    )

    # 2. Resúmenes en minutos
    _run(
        """
        ALTER TABLE attendance_summaries
            ADD COLUMN IF NOT EXISTS minutos_laborados integer NOT NULL DEFAULT 0,
            ADD COLUMN IF NOT EXISTS minutos_comida integer NOT NULL DEFAULT 0;;
        UPDATE attendance_summaries
           SET minutos_laborados = coalesce(laborado_segundos, 0) / 60,
               minutos_comida = coalesce(comida_segundos, 0) / 60;;
        ALTER TABLE attendance_summaries
            DROP COLUMN IF EXISTS horas_trabajadas,
            DROP COLUMN IF EXISTS horas_comida,
            DROP COLUMN IF EXISTS horas_extra,
            DROP COLUMN IF EXISTS horas_extra_dobles,
            DROP COLUMN IF EXISTS horas_extra_triples,
            DROP COLUMN IF EXISTS retardo_segundos,
            DROP COLUMN IF EXISTS salida_anticipada_segundos,
            DROP COLUMN IF EXISTS laborado_segundos,
            DROP COLUMN IF EXISTS comida_segundos,
            DROP COLUMN IF EXISTS duracion_turno_segundos,
            DROP COLUMN IF EXISTS minutos_retardo_descontados,
            DROP COLUMN IF EXISTS dias_pagaderos
        """
    )

    # 3. Tiempo extra en minutos
    _run(
        """
        ALTER TABLE overtime_authorizations
            ADD COLUMN IF NOT EXISTS minutos_detectados integer NOT NULL DEFAULT 0,
            ADD COLUMN IF NOT EXISTS minutos_autorizados integer NOT NULL DEFAULT 0;;
        UPDATE overtime_authorizations
           SET minutos_detectados = round(coalesce(horas_detectadas, 0) * 60)::int,
               minutos_autorizados = round(coalesce(horas_autorizadas, 0) * 60)::int;;
        ALTER TABLE overtime_authorizations
            DROP COLUMN IF EXISTS horas_detectadas,
            DROP COLUMN IF EXISTS horas_autorizadas;;
        ALTER TABLE overtime_authorizations
            ADD CONSTRAINT ck_overtime_minutos CHECK (minutos_detectados >= 0 AND minutos_autorizados >= 0)
        """
    )


def downgrade() -> None:
    # Restaura columnas (vacías o derivadas); el horario por día se conserva.
    _run(
        """
        ALTER TABLE overtime_authorizations DROP CONSTRAINT IF EXISTS ck_overtime_minutos;;
        ALTER TABLE overtime_authorizations
            ADD COLUMN IF NOT EXISTS horas_detectadas numeric(5,2) NOT NULL DEFAULT 0,
            ADD COLUMN IF NOT EXISTS horas_autorizadas numeric(5,2) NOT NULL DEFAULT 0;;
        UPDATE overtime_authorizations SET horas_detectadas = minutos_detectados / 60.0, horas_autorizadas = minutos_autorizados / 60.0;;
        ALTER TABLE overtime_authorizations DROP COLUMN IF EXISTS minutos_detectados, DROP COLUMN IF EXISTS minutos_autorizados;;
        ALTER TABLE attendance_summaries
            ADD COLUMN IF NOT EXISTS horas_trabajadas numeric(5,2) NOT NULL DEFAULT 0,
            ADD COLUMN IF NOT EXISTS horas_comida numeric(4,2) DEFAULT 0,
            ADD COLUMN IF NOT EXISTS horas_extra numeric(5,2) DEFAULT 0,
            ADD COLUMN IF NOT EXISTS horas_extra_dobles numeric(5,2) DEFAULT 0,
            ADD COLUMN IF NOT EXISTS horas_extra_triples numeric(5,2) DEFAULT 0,
            ADD COLUMN IF NOT EXISTS retardo_segundos integer NOT NULL DEFAULT 0,
            ADD COLUMN IF NOT EXISTS salida_anticipada_segundos integer NOT NULL DEFAULT 0,
            ADD COLUMN IF NOT EXISTS laborado_segundos integer NOT NULL DEFAULT 0,
            ADD COLUMN IF NOT EXISTS comida_segundos integer NOT NULL DEFAULT 0,
            ADD COLUMN IF NOT EXISTS duracion_turno_segundos integer NOT NULL DEFAULT 0,
            ADD COLUMN IF NOT EXISTS minutos_retardo_descontados integer NOT NULL DEFAULT 0,
            ADD COLUMN IF NOT EXISTS dias_pagaderos numeric(6,4) NOT NULL DEFAULT 1;;
        UPDATE attendance_summaries SET laborado_segundos = minutos_laborados * 60, comida_segundos = minutos_comida * 60;;
        ALTER TABLE attendance_summaries DROP COLUMN IF EXISTS minutos_laborados, DROP COLUMN IF EXISTS minutos_comida;;
        UPDATE break_schedule_overrides SET tipo = 'picnic' WHERE tipo = 'descanso';;
        ALTER TABLE break_schedule_overrides ADD COLUMN IF NOT EXISTS pausa_id varchar(50);;
        ALTER TABLE shifts
            ADD COLUMN IF NOT EXISTS hora_inicio_comida time,
            ADD COLUMN IF NOT EXISTS hora_fin_comida time,
            ADD COLUMN IF NOT EXISTS minutos_comida integer DEFAULT 60,
            ADD COLUMN IF NOT EXISTS comida_descontable boolean NOT NULL DEFAULT true,
            ADD COLUMN IF NOT EXISTS hora_inicio_picnic time,
            ADD COLUMN IF NOT EXISTS hora_fin_picnic time,
            ADD COLUMN IF NOT EXISTS minutos_picnic integer DEFAULT 10,
            ADD COLUMN IF NOT EXISTS picnic_descontable boolean DEFAULT false,
            ADD COLUMN IF NOT EXISTS pausas_adicionales jsonb NOT NULL DEFAULT '[]'::jsonb
        """
    )
