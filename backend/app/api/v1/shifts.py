import uuid
from typing import List
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import get_current_user, get_db
from app.models.shift import Shift, UserShift
from app.models.user import BiometricUser
from app.schemas.auth import UserProfile
from app.schemas.labor import DayScheduleOut
from app.schemas.shift import ShiftCreate, ShiftResponse, ShiftUpdate, UserShiftAssign
from app.core.hoy import hoy_mx

router = APIRouter(prefix="/shifts", tags=["Turnos y Horarios"])


async def _shift_response(db: AsyncSession, s: Shift) -> ShiftResponse:
    from datetime import date as dt_date
    from app.core.labor_law import schedule_effective_minutes
    from app.models.shift_day_schedule import ShiftDaySchedule
    from app.services.schedule_resolver import shift_to_day_schedules

    today = hoy_mx()
    assigned = (await db.execute(
        select(func.count(func.distinct(UserShift.biometric_user_id)))
        .join(BiometricUser, BiometricUser.id == UserShift.biometric_user_id)
        .where(
            UserShift.shift_id == s.id,
            (UserShift.end_date.is_(None) | (UserShift.end_date >= today)),
            BiometricUser.is_active.is_(True),
        )
    )).scalar() or 0
    rows = (await db.execute(
        select(ShiftDaySchedule).where(ShiftDaySchedule.shift_id == s.id).order_by(ShiftDaySchedule.dia_semana)
    )).scalars().all()
    return ShiftResponse(
        id=s.id, nombre=s.nombre, tolerancia_minutos=s.tolerancia_minutos, retardo_mayor_minutos=s.retardo_mayor_minutos,
        salida_automatica=bool(s.salida_automatica), is_active=s.is_active,
        hora_entrada=s.hora_entrada, hora_salida=s.hora_salida, dias_laborales=list(s.dias_laborales or []),
        dias=[DayScheduleOut.model_validate(r) for r in rows],
        efectivo_semanal_minutos=schedule_effective_minutes(shift_to_day_schedules(s, rows)),
        assigned_employees_count=assigned, created_at=s.created_at, updated_at=s.updated_at,
    )


@router.get("", response_model=List[ShiftResponse])
async def list_shifts(
    db: AsyncSession = Depends(get_db),
    current_user: UserProfile = Depends(get_current_user),
):
    """Turnos con sus reglas y su horario por día."""
    shifts = (await db.execute(select(Shift).order_by(Shift.nombre.asc()))).scalars().all()
    return [await _shift_response(db, s) for s in shifts]


@router.post("", response_model=ShiftResponse, status_code=status.HTTP_201_CREATED)
async def create_shift(
    payload: ShiftCreate,
    db: AsyncSession = Depends(get_db),
    current_user: UserProfile = Depends(get_current_user),
):
    """Crea un turno con su horario por día. Se rechaza si no cumple la jornada máxima de la semana actual."""
    from app.api.v1.labor import _compliance_report, _to_day_schedules
    from app.models.shift_day_schedule import ShiftDaySchedule
    from app.services.app_settings import get_week_start
    from app.services.schedule_resolver import sync_shift_summary

    report = _compliance_report(_to_day_schedules(payload.dias), await get_week_start(db))
    if not report["semana_actual"]["cumple"] and not (payload.forzar and current_user.role in ("admin", "superadmin")):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"mensaje": "El horario no cumple la LFT para la semana actual.", "cumplimiento": report},
        )
    first = sorted(payload.dias, key=lambda d: d.dia_semana)[0]
    new_shift = Shift(
        id=uuid.uuid4(),
        nombre=payload.nombre,
        tolerancia_minutos=payload.tolerancia_minutos,
        retardo_mayor_minutos=payload.retardo_mayor_minutos,
        salida_automatica=payload.salida_automatica,
        is_active=payload.is_active,
        hora_entrada=first.hora_entrada,
        hora_salida=first.hora_salida,
        dias_laborales=[],
    )
    db.add(new_shift)
    rows = [ShiftDaySchedule(id=uuid.uuid4(), shift_id=new_shift.id, **d.model_dump()) for d in payload.dias]
    db.add_all(rows)
    sync_shift_summary(new_shift, rows)
    await db.commit()
    await db.refresh(new_shift)
    return await _shift_response(db, new_shift)


@router.put("/{shift_id}", response_model=ShiftResponse)
async def update_shift(
    shift_id: uuid.UUID,
    payload: ShiftUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: UserProfile = Depends(get_current_user),
):
    """Actualiza las reglas del turno (el horario se edita en PUT /shifts/{id}/days)."""
    shift = await db.get(Shift, shift_id)
    if not shift:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Turno no encontrado")
    for field, val in payload.model_dump(exclude_unset=True).items():
        setattr(shift, field, val)
    await db.commit()
    await db.refresh(shift)
    return await _shift_response(db, shift)


@router.delete("/{shift_id}", status_code=status.HTTP_200_OK)
async def delete_shift(
    shift_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: UserProfile = Depends(get_current_user),
):
    """Elimina o desactiva un turno laboral."""
    stmt = select(Shift).where(Shift.id == shift_id)
    res = await db.execute(stmt)
    shift = res.scalar_one_or_none()
    if not shift:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Turno no encontrado")

    await db.delete(shift)
    await db.commit()
    return {"message": "Turno eliminado exitosamente"}


@router.post("/assign", status_code=status.HTTP_200_OK)
async def assign_shift_to_user(
    payload: UserShiftAssign,
    db: AsyncSession = Depends(get_db),
    current_user: UserProfile = Depends(get_current_user),
):
    """Asigna un turno de trabajo a un empleado a partir de una fecha determinada."""
    stmt_user = select(BiometricUser).where(BiometricUser.id == payload.user_id)
    res_user = await db.execute(stmt_user)
    if not res_user.scalar_one_or_none():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Usuario no encontrado")

    stmt_shift = select(Shift).where(Shift.id == payload.shift_id)
    res_shift = await db.execute(stmt_shift)
    if not res_shift.scalar_one_or_none():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Turno no encontrado")

    # Cerrar asignaciones anteriores activas para evitar solapamientos
    stmt_prev = select(UserShift).where(
        UserShift.biometric_user_id == payload.user_id,
        UserShift.end_date.is_(None),
    )
    prev_assignments = (await db.execute(stmt_prev)).scalars().all()
    for prev in prev_assignments:
        prev.end_date = payload.start_date

    assignment = UserShift(
        id=uuid.uuid4(),
        biometric_user_id=payload.user_id,
        shift_id=payload.shift_id,
        start_date=payload.start_date,
        end_date=payload.end_date,
    )
    db.add(assignment)
    await db.commit()
    return {"message": "Turno asignado exitosamente al empleado."}


@router.get("/assignments", status_code=status.HTTP_200_OK)
async def list_shift_assignments(
    db: AsyncSession = Depends(get_db),
    current_user: UserProfile = Depends(get_current_user),
):
    """Lista las asignaciones vigentes de turnos a colaboradores."""
    stmt = (
        select(UserShift)
        .options(selectinload(UserShift.user), selectinload(UserShift.shift))
        .order_by(UserShift.start_date.desc())
    )
    res = await db.execute(stmt)
    assignments = res.scalars().all()

    items = []
    for a in assignments:
        emp_name = None
        if a.user:
            emp_name = a.user.nombre_reloj or a.user.name
        items.append({
            "id": str(a.id),
            "user_id": str(a.biometric_user_id),
            "employee_pin": a.user.pin if a.user else None,
            "employee_name": emp_name,
            "shift_id": str(a.shift_id),
            "shift_name": a.shift.nombre if a.shift else None,
            "start_date": a.start_date.isoformat() if a.start_date else None,
            "end_date": a.end_date.isoformat() if a.end_date else None,
        })
    return items
