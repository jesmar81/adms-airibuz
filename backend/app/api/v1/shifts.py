import uuid
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import get_current_user, get_db
from app.models.shift import Shift, UserShift
from app.models.user import BiometricUser
from app.schemas.auth import UserProfile
from app.schemas.shift import ShiftCreate, ShiftResponse, ShiftUpdate, UserShiftAssign

router = APIRouter(prefix="/shifts", tags=["Turnos y Horarios"])


@router.get("", response_model=List[ShiftResponse])
async def list_shifts(
    db: AsyncSession = Depends(get_db),
    current_user: UserProfile = Depends(get_current_user),
):
    """Consulta los turnos laborales configurados en la organización."""
    stmt = select(Shift).order_by(Shift.nombre.asc())
    res = await db.execute(stmt)
    shifts = res.scalars().all()

    from datetime import date as dt_date
    today = dt_date.today()

    # Contar empleados asignados activos por turno
    results = []
    for s in shifts:
        count_stmt = (
            select(func.count(func.distinct(UserShift.biometric_user_id)))
            .join(BiometricUser, BiometricUser.id == UserShift.biometric_user_id)
            .where(
                UserShift.shift_id == s.id,
                (UserShift.end_date.is_(None) | (UserShift.end_date >= today)),
                BiometricUser.is_active == True,
            )
        )
        assigned_count = (await db.execute(count_stmt)).scalar() or 0
        resp = ShiftResponse(
            id=s.id,
            nombre=s.nombre,
            hora_entrada=s.hora_entrada,
            hora_salida=s.hora_salida,
            tolerancia_minutos=s.tolerancia_minutos,
            retardo_mayor_minutos=s.retardo_mayor_minutos,
            dias_laborales=s.dias_laborales,
            is_active=s.is_active,
            hora_inicio_comida=s.hora_inicio_comida,
            hora_fin_comida=s.hora_fin_comida,
            minutos_comida=s.minutos_comida,
            salida_automatica=s.salida_automatica,
            assigned_employees_count=assigned_count,
            created_at=s.created_at,
            updated_at=s.updated_at,
        )
        results.append(resp)

    return results


@router.post("", response_model=ShiftResponse, status_code=status.HTTP_201_CREATED)
async def create_shift(
    payload: ShiftCreate,
    db: AsyncSession = Depends(get_db),
    current_user: UserProfile = Depends(get_current_user),
):
    """Crea una nueva plantilla de turno laboral con horarios de comida, tolerancias y salida automática."""
    new_shift = Shift(
        id=uuid.uuid4(),
        nombre=payload.nombre,
        hora_entrada=payload.hora_entrada,
        hora_salida=payload.hora_salida,
        tolerancia_minutos=payload.tolerancia_minutos,
        retardo_mayor_minutos=payload.retardo_mayor_minutos,
        dias_laborales=payload.dias_laborales,
        is_active=payload.is_active,
        hora_inicio_comida=payload.hora_inicio_comida,
        hora_fin_comida=payload.hora_fin_comida,
        minutos_comida=payload.minutos_comida or 60,
        salida_automatica=payload.salida_automatica or False,
        hora_inicio_picnic=payload.hora_inicio_picnic,
        hora_fin_picnic=payload.hora_fin_picnic,
        minutos_picnic=payload.minutos_picnic if payload.minutos_picnic is not None else 10,
        picnic_descontable=payload.picnic_descontable or False,
        pausas_adicionales=[p.model_dump() for p in (payload.pausas_adicionales or [])],
    )
    db.add(new_shift)
    await db.commit()
    await db.refresh(new_shift)
    return new_shift


@router.put("/{shift_id}", response_model=ShiftResponse)
async def update_shift(
    shift_id: uuid.UUID,
    payload: ShiftUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: UserProfile = Depends(get_current_user),
):
    """Actualiza la configuración de un turno laboral existente."""
    stmt = select(Shift).where(Shift.id == shift_id)
    res = await db.execute(stmt)
    shift = res.scalar_one_or_none()
    if not shift:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Turno no encontrado")

    update_data = payload.model_dump(exclude_unset=True)
    for field, val in update_data.items():
        if field == "pausas_adicionales" and val is not None:
            val = [p.model_dump() if hasattr(p, "model_dump") else p for p in val]
        setattr(shift, field, val)

    await db.commit()
    await db.refresh(shift)
    return shift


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
