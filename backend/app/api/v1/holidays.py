import uuid
from datetime import date, timedelta
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select, extract
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_db
from app.models.holiday import Holiday
from app.schemas.auth import UserProfile
from app.schemas.holiday import HolidayCreate, HolidayResponse, HolidayUpdate

router = APIRouter(prefix="/holidays", tags=["Días Festivos y Extra de Empresa"])


def get_nth_weekday_of_month(year: int, month: int, nth: int, target_weekday: int) -> date:
    """
    Calcula el n-ésimo día de la semana de un mes (1=Lunes .. 7=Domingo).
    Ej. Primer lunes de febrero (nth=1, target_weekday=1), Tercer lunes de marzo (nth=3, target_weekday=1).
    """
    first_day = date(year, month, 1)
    day_offset = (target_weekday - first_day.isoweekday()) % 7
    first_target = first_day + timedelta(days=day_offset)
    return first_target + timedelta(weeks=(nth - 1))


@router.get("", response_model=List[HolidayResponse])
async def list_holidays(
    year: Optional[int] = Query(None),
    tipo: Optional[str] = Query(None),
    db: AsyncSession = Depends(get_db),
    current_user: UserProfile = Depends(get_current_user),
):
    """Consulta el catálogo de días festivos oficiales y días inhábiles de la empresa."""
    stmt = select(Holiday).order_by(Holiday.fecha.asc())
    if year:
        stmt = stmt.where(extract("year", Holiday.fecha) == year)
    if tipo:
        stmt = stmt.where(Holiday.tipo == tipo)

    res = await db.execute(stmt)
    return res.scalars().all()


@router.post("", response_model=HolidayResponse, status_code=status.HTTP_201_CREATED)
async def create_holiday(
    payload: HolidayCreate,
    db: AsyncSession = Depends(get_db),
    current_user: UserProfile = Depends(get_current_user),
):
    """Registra un día festivo oficial o día no laborable asignado por la empresa."""
    # Verificar si ya existe un registro para esa fecha
    stmt = select(Holiday).where(Holiday.fecha == payload.fecha)
    res = await db.execute(stmt)
    if res.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Ya existe un día festivo registrado para la fecha {payload.fecha}",
        )

    holiday = Holiday(
        id=uuid.uuid4(),
        fecha=payload.fecha,
        nombre=payload.nombre,
        tipo=payload.tipo,
        con_goce_sueldo=payload.con_goce_sueldo,
        requiere_checada=payload.requiere_checada,
        descripcion=payload.descripcion,
    )
    db.add(holiday)
    await db.commit()
    await db.refresh(holiday)
    return holiday


@router.put("/{holiday_id}", response_model=HolidayResponse)
async def update_holiday(
    holiday_id: uuid.UUID,
    payload: HolidayUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: UserProfile = Depends(get_current_user),
):
    """Actualiza la información, tipo o condiciones de un día festivo."""
    stmt = select(Holiday).where(Holiday.id == holiday_id)
    res = await db.execute(stmt)
    holiday = res.scalar_one_or_none()
    if not holiday:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Día festivo no encontrado")

    update_data = payload.model_dump(exclude_unset=True)
    if "fecha" in update_data and update_data["fecha"] != holiday.fecha:
        stmt_check = select(Holiday).where(Holiday.fecha == update_data["fecha"])
        existing = (await db.execute(stmt_check)).scalar_one_or_none()
        if existing:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Ya existe otro día festivo registrado para la fecha {update_data['fecha']}",
            )

    for field, val in update_data.items():
        setattr(holiday, field, val)

    await db.commit()
    await db.refresh(holiday)
    return holiday


@router.delete("/{holiday_id}", status_code=status.HTTP_200_OK)
async def delete_holiday(
    holiday_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: UserProfile = Depends(get_current_user),
):
    """Elimina un día festivo de la configuración."""
    stmt = select(Holiday).where(Holiday.id == holiday_id)
    res = await db.execute(stmt)
    holiday = res.scalar_one_or_none()
    if not holiday:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Día festivo no encontrado")

    await db.delete(holiday)
    await db.commit()
    return {"message": "Día festivo eliminado exitosamente"}


@router.post("/seed-year/{year}", response_model=List[HolidayResponse])
async def seed_mexican_holidays_for_year(
    year: int,
    db: AsyncSession = Depends(get_db),
    current_user: UserProfile = Depends(get_current_user),
):
    """
    Genera automáticamente los días festivos de descanso obligatorio en México según el Art. 74 de la LFT:
    - 1 de enero: Año Nuevo
    - 1er lunes de febrero: Día de la Constitución
    - 3er lunes de marzo: Natalicio de Benito Juárez
    - 1 de mayo: Día del Trabajo
    - 16 de septiembre: Día de la Independencia
    - 3er lunes de noviembre: Día de la Revolución Mexicana
    - 25 de diciembre: Navidad
    """
    lft_holidays = [
        (date(year, 1, 1), "Año Nuevo", "Primer día del año calendario (Art. 74 LFT I)"),
        (get_nth_weekday_of_month(year, 2, 1, 1), "Día de la Constitución", "Primer lunes de febrero en conmemoración del 5 de febrero (Art. 74 LFT II)"),
        (get_nth_weekday_of_month(year, 3, 3, 1), "Natalicio de Benito Juárez", "Tercer lunes de marzo en conmemoración del 21 de marzo (Art. 74 LFT III)"),
        (date(year, 5, 1), "Día del Trabajo", "Día Internacional del Trabajo (Art. 74 LFT IV)"),
        (date(year, 9, 16), "Día de la Independencia", "Conmemoración del inicio de la Independencia Nacional (Art. 74 LFT V)"),
        (get_nth_weekday_of_month(year, 11, 3, 1), "Revolución Mexicana", "Tercer lunes de noviembre en conmemoración del 20 de noviembre (Art. 74 LFT VI)"),
        (date(year, 12, 25), "Navidad", "Natividad (Art. 74 LFT VIII)"),
    ]

    # Si es año de transmisión del Poder Ejecutivo (cada 6 años a partir de 2024: 2024, 2030, etc.)
    if (year - 2024) % 6 == 0:
        lft_holidays.append(
            (date(year, 10, 1), "Transmisión del Poder Ejecutivo Federal", "Toma de posesión presidencial (Art. 74 LFT VII)")
        )

    results = []
    for d, name, desc in lft_holidays:
        stmt = select(Holiday).where(Holiday.fecha == d)
        existing = (await db.execute(stmt)).scalar_one_or_none()
        if not existing:
            h = Holiday(
                id=uuid.uuid4(),
                fecha=d,
                nombre=name,
                tipo="oficial_lft",
                con_goce_sueldo=True,
                requiere_checada=False,
                descripcion=desc,
            )
            db.add(h)
            results.append(h)
        else:
            results.append(existing)

    await db.commit()
    for h in results:
        await db.refresh(h)
    return results
