"""
Candado de periodos de nómina: una vez cerrado un periodo, nada que afecte a sus fechas puede
recalcularse ni modificarse sin reabrirlo formalmente (con motivo y nueva versión).
"""
from datetime import date, datetime
from typing import Optional
import zoneinfo

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.payroll_period import PayrollPeriod

OPEN_STATUSES = ("abierto",)
_MX = zoneinfo.ZoneInfo("America/Mexico_City")


def local_date(dt: datetime) -> date:
    """Fecha laboral (hora de México) de un instante con zona horaria."""
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=_MX)
    return dt.astimezone(_MX).date()


async def locked_period_for(db: AsyncSession, fecha: date) -> Optional[PayrollPeriod]:
    """Devuelve el periodo NO abierto (cerrado/enviado) que contiene `fecha`, si existe."""
    stmt = (
        select(PayrollPeriod)
        .where(
            PayrollPeriod.fecha_inicio <= fecha,
            PayrollPeriod.fecha_fin >= fecha,
            PayrollPeriod.status.notin_(OPEN_STATUSES),
        )
        .limit(1)
    )
    res = await db.execute(stmt)
    return res.scalar_one_or_none()


async def assert_date_unlocked(db: AsyncSession, fecha: date, accion: str = "modificar") -> None:
    """Lanza 409 si la fecha pertenece a un periodo cerrado."""
    period = await locked_period_for(db, fecha)
    if period is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"No se puede {accion}: la fecha {fecha.isoformat()} pertenece al periodo "
                f"'{period.nombre}' con estatus '{period.status}'. Reabra el periodo (con motivo) para corregir."
            ),
        )
