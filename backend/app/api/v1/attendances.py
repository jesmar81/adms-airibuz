import uuid
from datetime import datetime, timezone
from typing import Optional
from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import get_current_user, get_db
from app.models.attendance import AttendanceLog
from app.models.device import Device
from app.models.user import BiometricUser
from app.schemas.attendance import (
    AttendanceLogResponse,
    AttendanceManualCreate,
    AttendanceManualUpdate,
    STATUS_LABELS,
    VERIFY_LABELS,
)
from app.schemas.auth import UserProfile

router = APIRouter(prefix="/attendances", tags=["Asistencias"])


@router.get("", response_model=dict)
async def list_attendances(
    pin: Optional[str] = Query(None),
    device_id: Optional[uuid.UUID] = Query(None),
    start_date: Optional[datetime] = Query(None),
    end_date: Optional[datetime] = Query(None),
    page: int = Query(1, ge=1),
    limit: int = Query(50, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    current_user: UserProfile = Depends(get_current_user),
):
    """Consulta paginada del registro histórico de checadas de asistencia."""
    offset = (page - 1) * limit
    stmt = (
        select(AttendanceLog, Device.alias, BiometricUser.name, BiometricUser.photo)
        .outerjoin(Device, Device.id == AttendanceLog.device_id)
        .outerjoin(
            BiometricUser,
            (BiometricUser.pin == AttendanceLog.pin) & (BiometricUser.device_id == AttendanceLog.device_id),
        )
        .order_by(AttendanceLog.punch_time.desc())
        .offset(offset)
        .limit(limit)
    )
    count_stmt = select(func.count(AttendanceLog.id))

    if pin:
        stmt = stmt.where(AttendanceLog.pin == pin)
        count_stmt = count_stmt.where(AttendanceLog.pin == pin)
    if device_id:
        stmt = stmt.where(AttendanceLog.device_id == device_id)
        count_stmt = count_stmt.where(AttendanceLog.device_id == device_id)
    if start_date:
        stmt = stmt.where(AttendanceLog.punch_time >= start_date)
        count_stmt = count_stmt.where(AttendanceLog.punch_time >= start_date)
    if end_date:
        stmt = stmt.where(AttendanceLog.punch_time <= end_date)
        count_stmt = count_stmt.where(AttendanceLog.punch_time <= end_date)

    total_res = await db.execute(count_stmt)
    total = total_res.scalar() or 0

    logs_res = await db.execute(stmt)
    rows = logs_res.all()

    # AUD-001 & AUD-005: Determinar banderas is_bounce_discarded y has_adjustment
    from app.core.config import settings
    from app.models.adjustment import AttendanceAdjustment

    debounce_sec = getattr(settings, "ATTENDANCE_DEBOUNCE_SECONDS", 60)
    sorted_page_logs = sorted(rows, key=lambda r: (r[0].pin, r[0].punch_time))
    discarded_ids = set()
    for i in range(1, len(sorted_page_logs)):
        curr_log = sorted_page_logs[i][0]
        prev_log = sorted_page_logs[i - 1][0]
        if curr_log.pin == prev_log.pin:
            delta_sec = abs((curr_log.punch_time - prev_log.punch_time).total_seconds())
            if delta_sec < debounce_sec:
                discarded_ids.add(curr_log.id)

    log_ids = [log.id for log, _, _, _ in rows]
    adjusted_log_ids = set()
    if log_ids:
        stmt_adj = select(AttendanceAdjustment.attendance_log_id).where(
            AttendanceAdjustment.attendance_log_id.in_(log_ids),
            AttendanceAdjustment.status == "aprobado",
        )
        res_adj = await db.execute(stmt_adj)
        adjusted_log_ids = set(res_adj.scalars().all())

    items = []
    for log, dev_alias, user_name, user_photo in rows:
        items.append(
            {
                "id": log.id,
                "pin": log.pin,
                "employee_name": user_name or f"Empleado {log.pin}",
                "avatar_url": user_photo,
                "punch_time": log.punch_time,
                "status": log.status,
                "status_label": STATUS_LABELS.get(log.status, f"Estado {log.status}"),
                "verify_mode": log.verify_mode,
                "verify_label": VERIFY_LABELS.get(log.verify_mode, f"Modo {log.verify_mode}"),
                "device_alias": dev_alias or "Terminal Desconocida",
                "processed": log.processed,
                "is_manual": log.is_manual,
                "manual_reason": log.manual_reason,
                "operator": log.operator,
                "is_bounce_discarded": log.id in discarded_ids,
                "has_adjustment": log.id in adjusted_log_ids,
            }
        )

    return {"total": total, "page": page, "limit": limit, "items": items}


@router.get("/en-vivo", response_model=dict)
async def live_attendance_status(
    db: AsyncSession = Depends(get_db),
    current_user: UserProfile = Depends(get_current_user),
):
    """
    Reporte en vivo del día: quién no ha llegado, quién está en comida/descanso, quién no ha regresado
    a tiempo, quién regresó tarde y a quién le falta una checada. Cada checada trae el tipo deducido.
    """
    from app.services.live_status import live_status
    return await live_status(db)


@router.post("/manual", response_model=dict, status_code=201)
async def create_manual_punch(
    payload: AttendanceManualCreate,
    db: AsyncSession = Depends(get_db),
    current_user: UserProfile = Depends(get_current_user),
):
    """
    Inserta una checada manual autorizada con motivo de auditoría y recalcula la pre-nómina.
    """
    from fastapi import HTTPException, status
    stmt_user = select(BiometricUser).where(BiometricUser.pin == payload.pin).limit(1)
    res_user = await db.execute(stmt_user)
    user = res_user.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"No existe colaborador con PIN {payload.pin}")

    from app.services.period_lock import assert_date_unlocked, local_date
    if not (payload.manual_reason or "").strip():
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="El motivo es obligatorio.")
    await assert_date_unlocked(db, local_date(payload.punch_time), "registrar la checada manual")

    operator_name = current_user.full_name or current_user.username
    log = AttendanceLog(
        id=uuid.uuid4(),
        device_id=None,
        pin=payload.pin,
        punch_time=payload.punch_time,
        status=payload.status,
        verify_mode=0,
        workcode="MANUAL",
        raw_line=f"MANUAL\t{payload.pin}\t{payload.punch_time.isoformat()}\t{payload.status}",
        processed=False,
        is_manual=True,
        manual_reason=payload.manual_reason,
        operator=operator_name,
    )
    db.add(log)
    await db.commit()
    await db.refresh(log)

    # Recalcular jornada para reflejar en pre-nómina de inmediato
    try:
        from app.workers.tasks.summary_calculator import calculate_daily_summary_async
        await calculate_daily_summary_async(local_date(payload.punch_time), employee_pin=payload.pin)
    except Exception:
        pass

    return {
        "success": True,
        "message": "Checada manual registrada exitosamente",
        "id": str(log.id),
        "pin": log.pin,
        "punch_time": log.punch_time.isoformat(),
        "status": log.status,
        "operator": operator_name,
    }


@router.put("/{punch_id}", response_model=dict, status_code=202)
async def update_manual_punch(
    punch_id: uuid.UUID,
    payload: AttendanceManualUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: UserProfile = Depends(get_current_user),
):
    """
    Registro electrónico de jornada inmutable: una checada NO se modifica. Esta operación crea una
    solicitud de ajuste tipo 'editar' (pendiente de aprobación por otra persona) que conserva la
    checada original y aplica la corrección en el cálculo una vez aprobada.
    """
    from fastapi import HTTPException, status
    from app.api.v1.attendance_adjustments import ensure_user_profile_exists
    from app.models.adjustment import AttendanceAdjustment, AdjustmentStatus
    from app.services.period_lock import assert_date_unlocked, local_date

    log = (await db.execute(select(AttendanceLog).where(AttendanceLog.id == punch_id))).scalar_one_or_none()
    if not log:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Checada no encontrada")
    if not (payload.manual_reason or "").strip():
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="El motivo es obligatorio.")

    nueva_hora = payload.punch_time or log.punch_time
    await assert_date_unlocked(db, local_date(log.punch_time), "ajustar la checada")
    await assert_date_unlocked(db, local_date(nueva_hora), "ajustar la checada")

    solicitante_id = await ensure_user_profile_exists(db, current_user)
    adj = AttendanceAdjustment(
        id=uuid.uuid4(),
        tipo_ajuste="editar",
        attendance_log_id=log.id,
        pin=log.pin,
        fecha_hora_ajuste=nueva_hora,
        sentido=payload.status if payload.status is not None else log.status,
        motivo=payload.manual_reason.strip(),
        status=AdjustmentStatus.PENDIENTE.value,
        solicitado_por_user_id=solicitante_id,
        fecha_solicitud=datetime.now(timezone.utc),
    )
    db.add(adj)
    await db.commit()
    return {
        "success": True,
        "message": "La checada original se conserva. Se creó una solicitud de ajuste pendiente de aprobación.",
        "adjustment_id": str(adj.id),
        "status": adj.status,
    }


@router.delete("/{punch_id}")
async def delete_punch(
    punch_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: UserProfile = Depends(get_current_user),
):
    """
    AUD-005: El borrado físico de checadas en AttendanceLog está prohibido para preservar
    la inmutabilidad del registro de asistencia.
    Cualquier corrección o anulación debe realizarse mediante un ajuste auditado
    (AttendanceAdjustment) con usuario, fecha y motivo, conservando el registro original.
    """
    from fastapi import HTTPException, status
    raise HTTPException(
        status_code=status.HTTP_405_METHOD_NOT_ALLOWED,
        detail=(
            "Operación no permitida: El borrado físico de checadas biométricas no está permitido. "
            "Para corregir o anular una checada debe registrarse un ajuste auditado "
            "(AttendanceAdjustment) con usuario, fecha y motivo, preservando el registro original."
        ),
    )
