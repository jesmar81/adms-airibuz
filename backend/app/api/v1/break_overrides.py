import uuid
from datetime import datetime, timezone
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import get_current_user, get_db
from app.models.break_override import BreakScheduleOverride
from app.models.shift import Shift
from app.models.user import BiometricUser
from app.schemas.auth import UserProfile
from app.schemas.break_override import (
    BreakScheduleOverrideCreate,
    BreakScheduleOverrideResponse,
    BreakScheduleOverrideStatusUpdate,
)

router = APIRouter(prefix="/break-overrides", tags=["Excepciones de Horario de Comida y Picnic"])


@router.get("", response_model=List[BreakScheduleOverrideResponse])
async def list_break_overrides(
    status_filter: Optional[str] = Query(None, alias="status"),
    tipo_filter: Optional[str] = Query(None, alias="tipo"),
    user_id: Optional[uuid.UUID] = Query(None),
    shift_id: Optional[uuid.UUID] = Query(None),
    fecha: Optional[str] = Query(None),
    db: AsyncSession = Depends(get_db),
    current_user: UserProfile = Depends(get_current_user),
):
    """
    Lista las autorizaciones de cambio de horario de comida y descansos/picnic
    registradas por supervisores o administradores.
    """
    stmt = (
        select(BreakScheduleOverride)
        .options(
            selectinload(BreakScheduleOverride.user),
            selectinload(BreakScheduleOverride.shift),
        )
        .order_by(BreakScheduleOverride.fecha.desc(), BreakScheduleOverride.created_at.desc())
    )

    if status_filter:
        stmt = stmt.where(BreakScheduleOverride.status == status_filter)
    if tipo_filter:
        stmt = stmt.where(BreakScheduleOverride.tipo == tipo_filter)
    if user_id:
        stmt = stmt.where(BreakScheduleOverride.biometric_user_id == user_id)
    if shift_id:
        stmt = stmt.where(BreakScheduleOverride.shift_id == shift_id)
    if fecha:
        from datetime import date
        stmt = stmt.where(BreakScheduleOverride.fecha == date.fromisoformat(fecha))

    res = await db.execute(stmt)
    records = res.scalars().all()

    items = []
    for r in records:
        emp_name = None
        emp_pin = None
        if r.user:
            emp_pin = r.user.pin
            if r.user.nombres:
                emp_name = f"{r.user.nombres} {r.user.apellido_paterno or ''} {r.user.apellido_materno or ''}".strip()
            else:
                emp_name = r.user.nombre_reloj or r.user.name

        shift_title = r.shift.nombre if r.shift else None

        items.append(
            BreakScheduleOverrideResponse(
                id=r.id,
                biometric_user_id=r.biometric_user_id,
                shift_id=r.shift_id,
                fecha=r.fecha,
                tipo=r.tipo,
                pausa_id=r.pausa_id,
                hora_inicio_autorizada=r.hora_inicio_autorizada,
                hora_fin_autorizada=r.hora_fin_autorizada,
                minutos_autorizados=r.minutos_autorizados,
                motivo=r.motivo,
                status=r.status,
                autorizado_por=r.autorizado_por,
                rol_autorizador=r.rol_autorizador,
                aprobado_at=r.aprobado_at,
                created_at=r.created_at,
                updated_at=r.updated_at,
                employee_name=emp_name,
                employee_pin=emp_pin,
                shift_name=shift_title,
            )
        )
    return items


@router.post("", response_model=BreakScheduleOverrideResponse, status_code=status.HTTP_201_CREATED)
async def create_break_override(
    payload: BreakScheduleOverrideCreate,
    db: AsyncSession = Depends(get_db),
    current_user: UserProfile = Depends(get_current_user),
):
    """
    Registra una autorización de cambio o desplazamiento extraordinario
    en el horario de comida o descanso/picnic para un colaborador o turno completo.
    Puede ser emitido por un Supervisor o Superadmin.
    """
    # Validar que al menos se defina usuario o turno
    if not payload.biometric_user_id and not payload.shift_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Debe especificar al menos un colaborador o una plantilla de turno afectada.",
        )

    # Calcular minutos si no vienen provistos
    minutos = payload.minutos_autorizados
    if not minutos:
        ini_dt = datetime.combine(payload.fecha, payload.hora_inicio_autorizada)
        fin_dt = datetime.combine(payload.fecha, payload.hora_fin_autorizada)
        if fin_dt < ini_dt:
            # Cruce de medianoche
            from datetime import timedelta
            fin_dt += timedelta(days=1)
        minutos = max(1, int((fin_dt - ini_dt).total_seconds() // 60))

    user_obj = None
    if payload.biometric_user_id:
        user_obj = await db.get(BiometricUser, payload.biometric_user_id)
        if not user_obj:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Colaborador no encontrado.")

    shift_obj = None
    if payload.shift_id:
        shift_obj = await db.get(Shift, payload.shift_id)
        if not shift_obj:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Turno no encontrado.")

    autorizador = current_user.full_name or current_user.username
    rol = getattr(current_user, "role", "supervisor") or "supervisor"
    now_utc = datetime.now(timezone.utc)

    override = BreakScheduleOverride(
        id=uuid.uuid4(),
        biometric_user_id=payload.biometric_user_id,
        shift_id=payload.shift_id,
        fecha=payload.fecha,
        tipo=payload.tipo,
        pausa_id=payload.pausa_id,
        hora_inicio_autorizada=payload.hora_inicio_autorizada,
        hora_fin_autorizada=payload.hora_fin_autorizada,
        minutos_autorizados=minutos,
        motivo=payload.motivo,
        status=payload.status or "aprobado",
        autorizado_por=autorizador,
        rol_autorizador=rol,
        aprobado_at=now_utc if payload.status == "aprobado" else None,
    )

    db.add(override)
    await db.commit()
    await db.refresh(override)

    emp_name = None
    emp_pin = None
    if user_obj:
        emp_pin = user_obj.pin
        if user_obj.nombres:
            emp_name = f"{user_obj.nombres} {user_obj.apellido_paterno or ''} {user_obj.apellido_materno or ''}".strip()
        else:
            emp_name = user_obj.nombre_reloj or user_obj.name

    shift_title = shift_obj.nombre if shift_obj else None

    return BreakScheduleOverrideResponse(
        id=override.id,
        biometric_user_id=override.biometric_user_id,
        shift_id=override.shift_id,
        fecha=override.fecha,
        tipo=override.tipo,
        pausa_id=override.pausa_id,
        hora_inicio_autorizada=override.hora_inicio_autorizada,
        hora_fin_autorizada=override.hora_fin_autorizada,
        minutos_autorizados=override.minutos_autorizados,
        motivo=override.motivo,
        status=override.status,
        autorizado_por=override.autorizado_por,
        rol_autorizador=override.rol_autorizador,
        aprobado_at=override.aprobado_at,
        created_at=override.created_at or now_utc,
        updated_at=override.updated_at or now_utc,
        employee_name=emp_name,
        employee_pin=emp_pin,
        shift_name=shift_title,
    )


@router.put("/{override_id}/status", response_model=BreakScheduleOverrideResponse)
async def update_break_override_status(
    override_id: uuid.UUID,
    payload: BreakScheduleOverrideStatusUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: UserProfile = Depends(get_current_user),
):
    """
    Aprueba o rechaza una solicitud de cambio extraordinario de horario.
    """
    stmt = (
        select(BreakScheduleOverride)
        .options(
            selectinload(BreakScheduleOverride.user),
            selectinload(BreakScheduleOverride.shift),
        )
        .where(BreakScheduleOverride.id == override_id)
    )
    res = await db.execute(stmt)
    override = res.scalar_one_or_none()
    if not override:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Excepción no encontrada.")

    override.status = payload.status
    if payload.status == "aprobado":
        override.autorizado_por = current_user.full_name or current_user.username
        override.rol_autorizador = getattr(current_user, "role", "supervisor") or "supervisor"
        override.aprobado_at = datetime.now(timezone.utc)

    await db.commit()
    await db.refresh(override)

    emp_name = None
    emp_pin = None
    if override.user:
        emp_pin = override.user.pin
        emp_name = override.user.nombre_reloj or override.user.name

    shift_title = override.shift.nombre if override.shift else None

    return BreakScheduleOverrideResponse(
        id=override.id,
        biometric_user_id=override.biometric_user_id,
        shift_id=override.shift_id,
        fecha=override.fecha,
        tipo=override.tipo,
        pausa_id=override.pausa_id,
        hora_inicio_autorizada=override.hora_inicio_autorizada,
        hora_fin_autorizada=override.hora_fin_autorizada,
        minutos_autorizados=override.minutos_autorizados,
        motivo=override.motivo,
        status=override.status,
        autorizado_por=override.autorizado_por,
        rol_autorizador=override.rol_autorizador,
        aprobado_at=override.aprobado_at,
        created_at=override.created_at or datetime.now(timezone.utc),
        updated_at=override.updated_at or datetime.now(timezone.utc),
        employee_name=emp_name,
        employee_pin=emp_pin,
        shift_name=shift_title,
    )


@router.delete("/{override_id}")
async def delete_break_override(
    override_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: UserProfile = Depends(get_current_user),
):
    """
    Elimina un registro de cambio extraordinario de horario.
    """
    stmt = select(BreakScheduleOverride).where(BreakScheduleOverride.id == override_id)
    res = await db.execute(stmt)
    override = res.scalar_one_or_none()
    if not override:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Excepción no encontrada.")

    await db.delete(override)
    await db.commit()
    return {"success": True, "message": "Excepción de horario eliminada exitosamente."}
