"""
Sincronización de la hora de los relojes (ADMS/PUSH).

Comando verificado en el SilkFP-100TA (firmware Ver 8.0.1.2, Push 2.0.18) el 2026-12-15:
    C:<ID>:SET OPTIONS DateTime=<valor empaquetado>   ->  Return=0 y la siguiente checada sale con la hora correcta.
(`SET TIME ...` responde Return=0 pero NO cambia la hora.)

El valor es la fecha/hora LOCAL en el formato interno de ZKTeco:
    ((año % 100) * 12 * 31 + (mes - 1) * 31 + (día - 1)) * 86400 + hora * 3600 + minuto * 60 + segundo
(meses de 31 días "virtuales"; ejemplo publicado: 583080894 = 2018-02-22 14:54:54).

El valor se calcula en el instante en que el reloj recoge la orden (no al encolarla), para que no
quede desfasado por los ~20 s que tarda en consultar.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.command import CommandState, DeviceCommand

TIME_SYNC_PREFIX = "SET OPTIONS DateTime="
DAILY_SYNC_EVERY = timedelta(hours=24)
_DEFAULT_TZ = "America/Mexico_City"


def zk_packed_time(t: datetime) -> int:
    """Fecha/hora local -> entero del formato interno ZKTeco."""
    return ((t.year % 100) * 12 * 31 + (t.month - 1) * 31 + t.day - 1) * 86400 + (t.hour * 60 + t.minute) * 60 + t.second


def zk_unpack_time(v: int) -> datetime:
    """Inverso de zk_packed_time (para auditoría y pruebas). Año relativo a 2000."""
    secs = v % 86400
    days = v // 86400
    year, rest = divmod(days, 12 * 31)
    month, day = divmod(rest, 31)
    return datetime(2000 + year, month + 1, day + 1, secs // 3600, (secs // 60) % 60, secs % 60)


def device_local_now(device_tz: Optional[str]) -> datetime:
    try:
        tz = ZoneInfo(device_tz or _DEFAULT_TZ)
    except Exception:
        tz = ZoneInfo(_DEFAULT_TZ)
    return datetime.now(tz)


def is_time_sync(cmd_text: str) -> bool:
    return (cmd_text or "").startswith(TIME_SYNC_PREFIX)


def fill_time_sync(cmd: DeviceCommand, device_tz: Optional[str]) -> None:
    """Al despachar: escribe la hora de ESTE instante (queda en la bitácora de comandos)."""
    cmd.cmd_text = f"{TIME_SYNC_PREFIX}{zk_packed_time(device_local_now(device_tz))}"


async def queue_time_sync(db: AsyncSession, device_id: uuid.UUID) -> DeviceCommand:
    """Encola una sincronización de hora si no hay ya una esperando."""
    existing = (await db.execute(select(DeviceCommand).where(
        DeviceCommand.device_id == device_id,
        DeviceCommand.state == CommandState.PENDING,
        DeviceCommand.cmd_text.like(f"{TIME_SYNC_PREFIX}%"),
    ).limit(1))).scalar_one_or_none()
    if existing is not None:
        return existing
    cmd = DeviceCommand(id=uuid.uuid4(), device_id=device_id, cmd_text=TIME_SYNC_PREFIX, state=CommandState.PENDING)
    db.add(cmd)
    await db.flush()
    return cmd


async def queue_daily_sync_if_due(db: AsyncSession, device_id: uuid.UUID) -> bool:
    """Una sincronización cada 24 h corrige el desfase normal del reloj."""
    since = datetime.now(timezone.utc) - DAILY_SYNC_EVERY
    recent = (await db.execute(select(DeviceCommand.id).where(
        DeviceCommand.device_id == device_id,
        DeviceCommand.cmd_text.like(f"{TIME_SYNC_PREFIX}%"),
        DeviceCommand.state != CommandState.FAILED,
        DeviceCommand.created_at >= since,
    ).limit(1))).first()
    if recent:
        return False
    await queue_time_sync(db, device_id)
    return True
