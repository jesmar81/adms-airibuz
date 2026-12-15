"""
Tiempo extraordinario: detección (automática al calcular el día), autorización y rechazo.

Aquí solo se registran MINUTOS detectados/autorizados. La clasificación en dobles y triples es
semanal y la hace summary_calculator.recalculate_week_overtime() con los topes legales vigentes
(app.core.labor_law), por lo que después de cada cambio se recalcula el día.
"""
import uuid
from datetime import date, datetime, timezone
from typing import Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import get_current_user, get_db
from app.core import labor_law
from app.models.overtime import OvertimeAuthorization
from app.models.user import BiometricUser
from app.schemas.auth import UserProfile
from app.schemas.overtime import OvertimeApproval, OvertimeCreate, OvertimeResponse
from app.services.app_settings import get_week_start
from app.services.period_lock import assert_date_unlocked

router = APIRouter(prefix="/overtime", tags=["Tiempo Extra"])


async def _week_context(db: AsyncSession, ot: OvertimeAuthorization, week_start_dow: int) -> Dict:
    """Acumulado APROBADO de la semana (sin contar este registro) y advertencia contra los topes legales."""
    ws = labor_law.week_start_for(ot.fecha, week_start_dow)
    lim = labor_law.limits_for_week(ws)
    others = (await db.execute(select(OvertimeAuthorization).where(
        OvertimeAuthorization.biometric_user_id == ot.biometric_user_id,
        OvertimeAuthorization.fecha >= ws,
        OvertimeAuthorization.fecha <= lim.week_end,
        OvertimeAuthorization.status == "aprobado",
        OvertimeAuthorization.id != ot.id,
    ))).scalars().all()
    minutos = sum(int(a.minutos_autorizados or 0) for a in others)
    dias = len({a.fecha for a in others})
    propios = int(ot.minutos_autorizados or 0) if ot.status == "aprobado" else int(ot.minutos_detectados or 0)
    avisos = []
    if propios > lim.overtime_daily_minutes:
        avisos.append(f"Excede el máximo diario de {labor_law.minutes_to_hours(lim.overtime_daily_minutes)} h de tiempo extra.")
    if dias >= lim.overtime_max_days and ot.fecha not in {a.fecha for a in others}:
        avisos.append(f"Ya hay tiempo extra en {dias} días de la semana (máximo {lim.overtime_max_days}).")
    if minutos + propios > lim.overtime_double_minutes:
        avisos.append(f"La semana suma {minutos + propios} min; lo que exceda {lim.overtime_double_minutes} min se paga triple.")
    return {"semana_minutos_acumulados": minutos, "semana_dias_acumulados": dias, "lft_warning": " ".join(avisos) or None}


async def _response(db: AsyncSession, ot: OvertimeAuthorization, week_start_dow: int) -> OvertimeResponse:
    user = ot.user if "user" in ot.__dict__ else await db.get(BiometricUser, ot.biometric_user_id)
    return OvertimeResponse(
        id=ot.id, biometric_user_id=ot.biometric_user_id, employee_pin=user.pin if user else None,
        employee_name=user.nombre_completo if user else None, fecha=ot.fecha, minutos_detectados=int(ot.minutos_detectados or 0),
        minutos_autorizados=int(ot.minutos_autorizados or 0), tipo=ot.tipo, status=ot.status, motivo=ot.motivo,
        aprobado_por=ot.aprobado_por, aprobado_at=ot.aprobado_at, created_at=ot.created_at,
        **(await _week_context(db, ot, week_start_dow)),
    )


async def _recalculate(pin: Optional[str], fecha: date) -> None:
    from app.workers.tasks.summary_calculator import calculate_daily_summary_async
    if pin:
        await calculate_daily_summary_async(fecha, employee_pin=pin)


@router.get("", response_model=List[OvertimeResponse])
async def list_overtime(
    status_filter: Optional[str] = Query(None, alias="status"),
    user_id: Optional[uuid.UUID] = Query(None),
    fecha_inicio: Optional[date] = Query(None),
    fecha_fin: Optional[date] = Query(None),
    db: AsyncSession = Depends(get_db),
    current_user: UserProfile = Depends(get_current_user),
):
    """Tiempo extra detectado o registrado, con el acumulado semanal y avisos legales."""
    stmt = (
        select(OvertimeAuthorization)
        .options(selectinload(OvertimeAuthorization.user))
        .order_by(OvertimeAuthorization.fecha.desc(), OvertimeAuthorization.created_at.desc())
    )
    if status_filter:
        stmt = stmt.where(OvertimeAuthorization.status == status_filter)
    if user_id:
        stmt = stmt.where(OvertimeAuthorization.biometric_user_id == user_id)
    if fecha_inicio:
        stmt = stmt.where(OvertimeAuthorization.fecha >= fecha_inicio)
    if fecha_fin:
        stmt = stmt.where(OvertimeAuthorization.fecha <= fecha_fin)
    dow = await get_week_start(db)
    return [await _response(db, ot, dow) for ot in (await db.execute(stmt)).scalars().all()]


@router.post("", response_model=OvertimeResponse, status_code=status.HTTP_201_CREATED)
async def create_manual_overtime(
    payload: OvertimeCreate,
    db: AsyncSession = Depends(get_db),
    current_user: UserProfile = Depends(get_current_user),
):
    """Registra tiempo extra para un colaborador en una fecha (aprobado o pendiente)."""
    user = await db.get(BiometricUser, payload.biometric_user_id)
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Colaborador no encontrado")
    await assert_date_unlocked(db, payload.fecha, "registrar tiempo extra")

    ot = (await db.execute(select(OvertimeAuthorization).where(
        OvertimeAuthorization.biometric_user_id == payload.biometric_user_id,
        OvertimeAuthorization.fecha == payload.fecha,
    ))).scalar_one_or_none()
    aprobado = payload.status == "aprobado"
    if ot is None:
        ot = OvertimeAuthorization(biometric_user_id=payload.biometric_user_id, fecha=payload.fecha)
        db.add(ot)
    ot.minutos_detectados = payload.minutos
    ot.minutos_autorizados = payload.minutos if aprobado else 0
    ot.tipo = payload.tipo
    ot.status = payload.status
    ot.motivo = payload.motivo or "Tiempo extra registrado manualmente"
    ot.aprobado_por = current_user.full_name if aprobado else None
    ot.aprobado_at = datetime.now(timezone.utc) if aprobado else None
    await db.commit()
    await db.refresh(ot)
    await _recalculate(user.pin, ot.fecha)
    return await _response(db, ot, await get_week_start(db))


@router.put("/{overtime_id}/authorize", response_model=OvertimeResponse)
async def authorize_overtime(
    overtime_id: uuid.UUID,
    payload: OvertimeApproval,
    db: AsyncSession = Depends(get_db),
    current_user: UserProfile = Depends(get_current_user),
):
    """Aprueba (con los minutos autorizados) o rechaza el tiempo extra detectado."""
    ot = (await db.execute(
        select(OvertimeAuthorization).options(selectinload(OvertimeAuthorization.user)).where(OvertimeAuthorization.id == overtime_id)
    )).scalar_one_or_none()
    if not ot:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Registro de tiempo extra no encontrado")
    await assert_date_unlocked(db, ot.fecha, "autorizar tiempo extra")

    if payload.action == "rechazar":
        ot.status = "rechazado"
        ot.minutos_autorizados = 0
        ot.motivo = payload.motivo or "Rechazado por administración"
    else:
        if not payload.minutos_autorizados or payload.minutos_autorizados <= 0:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Los minutos autorizados deben ser mayores a cero")
        ot.status = "aprobado"
        ot.minutos_autorizados = payload.minutos_autorizados
        ot.tipo = payload.tipo
        ot.motivo = payload.motivo or "Tiempo extra autorizado"
    ot.aprobado_por = current_user.full_name
    ot.aprobado_at = datetime.now(timezone.utc)
    pin = ot.user.pin if ot.user else None
    await db.commit()
    await db.refresh(ot)
    await _recalculate(pin, ot.fecha)
    return await _response(db, ot, await get_week_start(db))


@router.delete("/{overtime_id}")
async def delete_overtime(
    overtime_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: UserProfile = Depends(get_current_user),
):
    """Elimina un registro de tiempo extra y recalcula el día."""
    ot = await db.get(OvertimeAuthorization, overtime_id)
    if not ot:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Registro no encontrado")
    await assert_date_unlocked(db, ot.fecha, "eliminar tiempo extra")
    user = await db.get(BiometricUser, ot.biometric_user_id)
    fecha = ot.fecha
    await db.delete(ot)
    await db.commit()
    await _recalculate(user.pin if user else None, fecha)
    return {"success": True, "message": "Registro de tiempo extra eliminado"}
