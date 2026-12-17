"""
Recuperar checadas guardadas en la memoria del reloj.

`DATA QUERY ATTLOG StartTime=…\tEndTime=…` hace que el reloj vuelva a subir las checadas de ese rango
por el canal normal (POST cdata table=ATTLOG). Probado en el SilkFP-100TA (push 2.0.18) el 17-dic-2026.
Las repetidas se descartan solas (único por reloj+PIN+hora), así que pedir de más no duplica nada.
Se pide por bloques de 7 días para no saturar al reloj.
"""
from __future__ import annotations

import uuid
from datetime import date, timedelta
from typing import List

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.command import CommandState, DeviceCommand

MAX_DIAS = 92
BLOQUE_DIAS = 7


def bloques(desde: date, hasta: date) -> List[tuple[date, date]]:
    out, ini = [], desde
    while ini <= hasta:
        fin = min(hasta, ini + timedelta(days=BLOQUE_DIAS - 1))
        out.append((ini, fin))
        ini = fin + timedelta(days=1)
    return out


def encolar(db: AsyncSession, device_id: uuid.UUID, desde: date, hasta: date) -> int:
    """Encola las consultas (hora local del reloj). Devuelve cuántas órdenes se crearon."""
    n = 0
    for ini, fin in bloques(desde, hasta):
        db.add(DeviceCommand(
            id=uuid.uuid4(), device_id=device_id, state=CommandState.PENDING,
            cmd_text=f"DATA QUERY ATTLOG StartTime={ini.isoformat()} 00:00:00\tEndTime={fin.isoformat()} 23:59:59",
        ))
        n += 1
    return n
