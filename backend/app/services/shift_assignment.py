"""Asignación de turno a un trabajador sin dejar dos turnos vigentes el mismo día."""
import uuid
from datetime import date, timedelta
from typing import Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.shift import UserShift


async def assign_shift(
    db: AsyncSession,
    user_id: uuid.UUID,
    shift_id: uuid.UUID,
    start_date: date,
    end_date: Optional[date] = None,
) -> Optional[UserShift]:
    """
    Asigna el turno desde start_date. La vigencia es inclusiva en ambos extremos,
    así que la asignación anterior termina el día previo (no el mismo día).
    Devuelve None si el trabajador ya tiene ese turno vigente desde antes.
    """
    abiertas = (await db.execute(
        select(UserShift).where(UserShift.biometric_user_id == user_id, UserShift.end_date.is_(None))
    )).scalars().all()
    for prev in abiertas:
        if prev.shift_id == shift_id and prev.start_date <= start_date and end_date is None:
            return None
    for prev in abiertas:
        if prev.start_date < start_date:
            prev.end_date = start_date - timedelta(days=1)
        else:
            # Nunca llegó a estar vigente antes del nuevo inicio: el nuevo la reemplaza.
            await db.delete(prev)
    nueva = UserShift(
        id=uuid.uuid4(), biometric_user_id=user_id, shift_id=shift_id,
        start_date=start_date, end_date=end_date,
    )
    db.add(nueva)
    return nueva
