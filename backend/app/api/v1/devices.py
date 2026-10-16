import uuid
from datetime import datetime, timezone
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_db
from app.models.command import CommandState, DeviceCommand
from app.models.device import Device, DeviceStatus
from app.schemas.auth import UserProfile
from app.schemas.command import DeviceCommandResponse
from app.schemas.device import DeviceCommandCreate, DeviceResponse, DeviceUpdate

router = APIRouter(prefix="/devices", tags=["Dispositivos Biométricos"])


@router.get("", response_model=List[DeviceResponse])
async def list_devices(
    status_filter: Optional[str] = Query(None, alias="status"),
    search: Optional[str] = Query(None),
    db: AsyncSession = Depends(get_db),
    current_user: UserProfile = Depends(get_current_user),
):
    """Consulta el listado de terminales registradas con estado de conectividad."""
    stmt = select(Device).order_by(Device.created_at.desc())
    if status_filter:
        stmt = stmt.where(Device.status == status_filter)
    if search:
        search_pattern = f"%{search}%"
        stmt = stmt.where((Device.alias.ilike(search_pattern)) | (Device.sn.ilike(search_pattern)))

    res = await db.execute(stmt)
    return res.scalars().all()


@router.get("/{device_id}", response_model=DeviceResponse)
async def get_device(
    device_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: UserProfile = Depends(get_current_user),
):
    """Obtiene el detalle y estado de una terminal específica."""
    stmt = select(Device).where(Device.id == device_id)
    res = await db.execute(stmt)
    device = res.scalar_one_or_none()
    if not device:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Terminal no encontrada")
    return device


@router.patch("/{device_id}", response_model=DeviceResponse)
async def update_device(
    device_id: uuid.UUID,
    payload: DeviceUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: UserProfile = Depends(get_current_user),
):
    """Actualiza configuración administrativa del dispositivo (alias, zona horaria)."""
    stmt = select(Device).where(Device.id == device_id)
    res = await db.execute(stmt)
    device = res.scalar_one_or_none()
    if not device:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Terminal no encontrada")

    if payload.alias is not None:
        device.alias = payload.alias
    if payload.timezone is not None:
        device.timezone = payload.timezone

    await db.commit()
    await db.refresh(device)
    return device


@router.get("/{device_id}/commands", response_model=List[DeviceCommandResponse])
async def list_device_commands(
    device_id: uuid.UUID,
    limit: int = Query(25, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    current_user: UserProfile = Depends(get_current_user),
):
    """Retorna el historial de comandos despachados a la terminal ordenados cronológicamente."""
    stmt = (
        select(DeviceCommand)
        .where(DeviceCommand.device_id == device_id)
        .order_by(DeviceCommand.cmd_id.desc())
        .limit(limit)
    )
    res = await db.execute(stmt)
    return res.scalars().all()


@router.post("/{device_id}/commands", response_model=DeviceCommandResponse, status_code=status.HTTP_202_ACCEPTED)
async def send_device_command(
    device_id: uuid.UUID,
    payload: DeviceCommandCreate,
    db: AsyncSession = Depends(get_db),
    current_user: UserProfile = Depends(get_current_user),
):
    """Encola un comando para ser ejecutado por el reloj checador en su próximo sondeo."""
    stmt = select(Device).where(Device.id == device_id)
    res = await db.execute(stmt)
    device = res.scalar_one_or_none()
    if not device:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Terminal no encontrada")

    cmd_type_upper = payload.command_type.strip().upper()
    if cmd_type_upper in ["SYNC_TIME", "SET_TIME", "SET TIME", "SYNCTIME"]:
        epoch = int(datetime.now(timezone.utc).timestamp())
        cmd_text = f"SET OPTIONS DateTime={epoch}"
    elif payload.custom_params:
        cmd_text = f"{payload.command_type.strip()} {payload.custom_params.strip()}"
    elif payload.custom_cmd:
        cmd_text = payload.custom_cmd.strip()
    else:
        cmd_text = payload.command_type.strip()

    new_cmd = DeviceCommand(
        id=uuid.uuid4(),
        device_id=device.id,
        cmd_text=cmd_text,
        state=CommandState.PENDING,
    )
    db.add(new_cmd)
    await db.commit()
    await db.refresh(new_cmd)
    return new_cmd
