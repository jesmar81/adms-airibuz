import uuid
from datetime import datetime, timezone
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, get_current_user
from app.models.adjustment import AttendanceAdjustment, AdjustmentStatus
from app.models.attendance import AttendanceLog
from app.models.user import BiometricUser
from app.models.user_profile import UserProfileModel
from app.schemas.adjustment import AdjustmentCreate, AdjustmentReject, AdjustmentResponse
from app.schemas.auth import UserProfile

router = APIRouter(prefix="/attendance-adjustments", tags=["Ajustes de Asistencia"])


async def ensure_user_profile_exists(db: AsyncSession, profile: UserProfile) -> uuid.UUID:
    """Asegura que el perfil de usuario exista en la tabla user_profiles para cumplir la llave foránea."""
    stmt = select(UserProfileModel).where(UserProfileModel.id == profile.id)
    res = await db.execute(stmt)
    existing = res.scalar_one_or_none()
    if not existing:
        new_prof = UserProfileModel(
            id=profile.id,
            username=profile.username,
            full_name=profile.full_name,
            role=profile.role,
            is_active=True,
        )
        db.add(new_prof)
        await db.flush()
    return profile.id


@router.post("", response_model=AdjustmentResponse, status_code=status.HTTP_201_CREATED)
async def create_adjustment_request(
    payload: AdjustmentCreate,
    db: AsyncSession = Depends(get_db),
    current_user: UserProfile = Depends(get_current_user),
):
    """
    Crea una solicitud formal de ajuste de asistencia (AUD-005, AUD-009).
    Requiere rol de supervisor o administrador.
    """
    if current_user.role not in ("supervisor", "admin"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Solo usuarios con rol supervisor o admin pueden solicitar ajustes",
        )

    # 1. Asegurar perfil solicitante en DB
    solicitante_id = await ensure_user_profile_exists(db, current_user)

    # 2. Validaciones según tipo
    if payload.tipo_ajuste in ("editar", "desactivar"):
        stmt = select(AttendanceLog).where(AttendanceLog.id == payload.attendance_log_id)
        res = await db.execute(stmt)
        log = res.scalar_one_or_none()
        if not log:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"No se encontró el registro biometrico con id {payload.attendance_log_id}",
            )

    # 3. Candado de periodo: no se ajustan fechas de periodos cerrados
    from app.services.period_lock import assert_date_unlocked, local_date
    await assert_date_unlocked(db, local_date(payload.fecha_hora_ajuste), "solicitar el ajuste")
    if payload.tipo_ajuste in ("editar", "desactivar"):
        await assert_date_unlocked(db, local_date(log.punch_time), "solicitar el ajuste")

    # 4. Crear solicitud
    adjustment = AttendanceAdjustment(
        id=uuid.uuid4(),
        tipo_ajuste=payload.tipo_ajuste,
        attendance_log_id=payload.attendance_log_id,
        pin=payload.pin,
        fecha_hora_ajuste=payload.fecha_hora_ajuste,
        sentido=payload.sentido,
        motivo=payload.motivo,
        con_goce_sueldo=bool(payload.con_goce_sueldo and payload.tipo_ajuste == "editar" and payload.sentido == 1),
        status=AdjustmentStatus.PENDIENTE.value,
        solicitado_por_user_id=solicitante_id,
        fecha_solicitud=datetime.now(timezone.utc),
    )
    db.add(adjustment)
    await db.commit()
    await db.refresh(adjustment)
    return adjustment


@router.get("", response_model=List[AdjustmentResponse])
async def list_adjustments(
    status_filter: Optional[str] = Query(None, alias="status"),
    pin: Optional[str] = None,
    tipo: Optional[str] = None,
    limit: int = 50,
    offset: int = 0,
    db: AsyncSession = Depends(get_db),
    current_user: UserProfile = Depends(get_current_user),
):
    """Lista las solicitudes de ajuste de asistencia registradas con filtros."""
    stmt = select(AttendanceAdjustment)
    if status_filter:
        stmt = stmt.where(AttendanceAdjustment.status == status_filter)
    if pin:
        stmt = stmt.where(AttendanceAdjustment.pin == pin)
    if tipo:
        stmt = stmt.where(AttendanceAdjustment.tipo_ajuste == tipo)

    stmt = stmt.order_by(AttendanceAdjustment.fecha_solicitud.desc()).offset(offset).limit(limit)
    res = await db.execute(stmt)
    return res.scalars().all()


@router.post("/{adjustment_id}/approve", response_model=AdjustmentResponse)
async def approve_adjustment(
    adjustment_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: UserProfile = Depends(get_current_user),
):
    """
    Aprueba una solicitud de ajuste de asistencia aplicando los cambios correspondientes (AUD-005).
    Requiere rol de admin y no ser el mismo usuario que la solicitó (segregación de funciones).
    """
    if current_user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Solo usuarios con rol admin pueden aprobar solicitudes de ajuste",
        )

    stmt = select(AttendanceAdjustment).where(AttendanceAdjustment.id == adjustment_id)
    res = await db.execute(stmt)
    adjustment = res.scalar_one_or_none()
    if not adjustment:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Solicitud de ajuste no encontrada")

    if adjustment.status != AdjustmentStatus.PENDIENTE.value:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"La solicitud ya se encuentra resuelta con estatus '{adjustment.status}'",
        )

    # Validar segregación de funciones: solicitante <> aprobador
    if adjustment.solicitado_por_user_id == current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Un usuario no puede aprobar su propia solicitud de ajuste (principio de segregación de funciones)",
        )

    from app.services.period_lock import assert_date_unlocked, local_date
    fechas_afectadas = {local_date(adjustment.fecha_hora_ajuste)}
    if adjustment.attendance_log_id is not None:
        original = await db.get(AttendanceLog, adjustment.attendance_log_id)
        if original is not None:
            fechas_afectadas.add(local_date(original.punch_time))
    for f in fechas_afectadas:
        await assert_date_unlocked(db, f, "aprobar el ajuste")

    aprobador_id = await ensure_user_profile_exists(db, current_user)

    # Si es tipo 'agregar', crear checada manual formal
    if adjustment.tipo_ajuste == "agregar":
        new_log = AttendanceLog(
            pin=adjustment.pin,
            punch_time=adjustment.fecha_hora_ajuste,
            status=adjustment.sentido,
            verify_mode=1,
            raw_line=f"ADJUSTMENT\t{adjustment.pin}\t{adjustment.fecha_hora_ajuste.isoformat()}\t{adjustment.sentido}",
            is_manual=True,
            manual_reason=f"Ajuste autorizado: {adjustment.motivo}",
            operator=current_user.full_name or current_user.username,
        )
        db.add(new_log)

    adjustment.status = AdjustmentStatus.APROBADO.value
    adjustment.aprobado_por_user_id = aprobador_id
    adjustment.fecha_aprobacion = datetime.now(timezone.utc)

    await db.commit()
    await db.refresh(adjustment)

    # Recalcular los días afectados (fecha nueva y, si es edición/desactivación, la fecha original)
    try:
        from app.workers.tasks.summary_calculator import calculate_daily_summary_async
        for f in sorted(fechas_afectadas):
            await calculate_daily_summary_async(f, employee_pin=adjustment.pin)
    except Exception:
        pass

    return adjustment


@router.post("/{adjustment_id}/reject", response_model=AdjustmentResponse)
async def reject_adjustment(
    adjustment_id: uuid.UUID,
    payload: AdjustmentReject,
    db: AsyncSession = Depends(get_db),
    current_user: UserProfile = Depends(get_current_user),
):
    """
    Rechaza una solicitud de ajuste de asistencia especificando motivo obligatorio.
    Requiere rol de admin o supervisor.
    """
    if current_user.role not in ("admin", "supervisor"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Solo usuarios con rol supervisor o admin pueden rechazar ajustes",
        )

    stmt = select(AttendanceAdjustment).where(AttendanceAdjustment.id == adjustment_id)
    res = await db.execute(stmt)
    adjustment = res.scalar_one_or_none()
    if not adjustment:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Solicitud de ajuste no encontrada")

    if adjustment.status != AdjustmentStatus.PENDIENTE.value:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"La solicitud ya se encuentra resuelta con estatus '{adjustment.status}'",
        )

    aprobador_id = await ensure_user_profile_exists(db, current_user)

    adjustment.status = AdjustmentStatus.RECHAZADO.value
    adjustment.aprobado_por_user_id = aprobador_id
    adjustment.fecha_aprobacion = datetime.now(timezone.utc)
    adjustment.motivo_rechazo = payload.motivo_rechazo

    await db.commit()
    await db.refresh(adjustment)
    return adjustment
