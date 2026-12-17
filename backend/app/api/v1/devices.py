import ipaddress
import uuid
from datetime import date, datetime, timedelta, timezone
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_db, require_permission
from app.models.command import CommandState, DeviceCommand
from app.core.red import es_ip_de_red
from app.models.device import Device, DeviceStatus
from app.schemas.auth import UserProfile
from app.schemas.command import DeviceCommandResponse
from app.schemas.device import DeviceBlockRequest, DeviceCommandCreate, DeviceResponse, DeviceUpdate

router = APIRouter(prefix="/devices", tags=["Dispositivos Biométricos"])


@router.get("", response_model=List[DeviceResponse])
async def list_devices(
    status_filter: Optional[str] = Query(None, alias="status"),
    auth_status: Optional[str] = Query(None, alias="auth_status"),
    search: Optional[str] = Query(None),
    db: AsyncSession = Depends(get_db),
    current_user: UserProfile = Depends(require_permission("devices", "read")),
):
    """Consulta el listado de terminales registradas con estado de conectividad y autorización."""
    stmt = select(Device).order_by(Device.created_at.desc())
    if status_filter:
        stmt = stmt.where(Device.status == status_filter)
    if auth_status:
        stmt = stmt.where(Device.authorization_status == auth_status)
    if search:
        search_pattern = f"%{search}%"
        stmt = stmt.where((Device.alias.ilike(search_pattern)) | (Device.sn.ilike(search_pattern)))

    res = await db.execute(stmt)
    return res.scalars().all()


@router.get("/{device_id}", response_model=DeviceResponse)
async def get_device(
    device_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: UserProfile = Depends(require_permission("devices", "read")),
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
    current_user: UserProfile = Depends(require_permission("devices", "update")),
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
    if payload.ip_permitida is not None:
        ip = payload.ip_permitida.strip()
        if ip:
            try:
                ip = str(ipaddress.ip_address(ip))
            except ValueError:
                raise HTTPException(status_code=422, detail=f"IP no válida: {payload.ip_permitida}")
        device.ip_permitida = ip or None

    await db.commit()
    await db.refresh(device)
    return device


@router.get("/{device_id}/commands", response_model=List[DeviceCommandResponse])
async def list_device_commands(
    device_id: uuid.UUID,
    limit: int = Query(25, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    current_user: UserProfile = Depends(require_permission("devices", "read")),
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
    current_user: UserProfile = Depends(require_permission("devices", "update")),
):
    """Encola un comando para ser ejecutado por el reloj checador en su próximo sondeo."""
    stmt = select(Device).where(Device.id == device_id)
    res = await db.execute(stmt)
    device = res.scalar_one_or_none()
    if not device:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Terminal no encontrada")

    cmd_type_upper = payload.command_type.strip().upper()
    if cmd_type_upper in ["SYNC_TIME", "SET_TIME", "SET TIME", "SYNCTIME"]:
        # Formato empaquetado de ZKTeco; la hora exacta se escribe al despachar (app.services.clock_sync).
        from app.services.clock_sync import queue_time_sync
        new_cmd = await queue_time_sync(db, device.id)
        await db.commit()
        await db.refresh(new_cmd)
        return new_cmd
    if payload.custom_params:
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


@router.post("/{device_id}/authorize", response_model=DeviceResponse)
async def authorize_device(
    device_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: UserProfile = Depends(require_permission("devices", "update")),
):
    """
    Autoriza un reloj checador en cuarentena o lo saca de la lista negra.
    Permite que la terminal conecte al ADMS y reporte marcajes.
    """
    stmt = select(Device).where(Device.id == device_id)
    res = await db.execute(stmt)
    device = res.scalar_one_or_none()
    if not device:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Terminal no encontrada")

    device.authorization_status = "authorized"
    device.authorized_at = datetime.now(timezone.utc)
    # Al autorizar, el reloj queda amarrado a la IP desde la que se conectó (si es de la red, no de Docker).
    if not device.ip_permitida and es_ip_de_red(device.ip_address):
        device.ip_permitida = device.ip_address
    device.blocked_reason = None
    device.blocked_at = None

    await db.commit()
    await db.refresh(device)
    return device


@router.post("/{device_id}/block", response_model=DeviceResponse)
async def block_device(
    device_id: uuid.UUID,
    payload: Optional[DeviceBlockRequest] = None,
    db: AsyncSession = Depends(get_db),
    current_user: UserProfile = Depends(require_permission("devices", "update")),
):
    """
    Envía el reloj checador a la LISTA NEGRA (Blacklist).
    Corta inmediatamente toda comunicación; la terminal no podrá reconectar
    a menos que un administrador la saque explícitamente de la lista negra.
    """
    stmt = select(Device).where(Device.id == device_id)
    res = await db.execute(stmt)
    device = res.scalar_one_or_none()
    if not device:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Terminal no encontrada")

    reason = payload.reason if payload and payload.reason else "Bloqueado por el administrador"
    device.authorization_status = "blocked"
    device.blocked_reason = reason
    device.blocked_at = datetime.now(timezone.utc)
    device.status = DeviceStatus.OFFLINE

    await db.commit()
    await db.refresh(device)
    return device


@router.post("/{device_id}/unblock", response_model=DeviceResponse)
async def unblock_device(
    device_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: UserProfile = Depends(require_permission("devices", "update")),
):
    """
    Saca un reloj de la LISTA NEGRA y lo reincorpora como terminal autorizada.
    """
    return await authorize_device(device_id=device_id, db=db, current_user=current_user)


# --------------------------------------------------------------- recuperar checadas de la memoria del reloj
class RecoverRequest(BaseModel):
    desde: date
    hasta: date


@router.post("/{device_id}/recuperar-checadas", status_code=status.HTTP_202_ACCEPTED)
async def recover_punches(
    device_id: uuid.UUID,
    payload: RecoverRequest,
    db: AsyncSession = Depends(get_db),
    current_user: UserProfile = Depends(require_permission("devices", "update")),
):
    """Pide al reloj que vuelva a subir las checadas del rango. Las repetidas se descartan solas."""
    from app.core.hoy import hoy_mx
    from app.services import attlog_recovery as rec

    device = await db.get(Device, device_id)
    if not device:
        raise HTTPException(status_code=404, detail="Reloj no encontrado")
    if device.authorization_status != "authorized":
        raise HTTPException(status_code=409, detail="El reloj no está autorizado.")
    if payload.hasta < payload.desde:
        raise HTTPException(status_code=422, detail="La fecha final es anterior a la inicial.")
    if payload.hasta > hoy_mx():
        raise HTTPException(status_code=422, detail="No se pueden pedir checadas de días que no han pasado.")
    if (payload.hasta - payload.desde).days + 1 > rec.MAX_DIAS:
        raise HTTPException(status_code=422, detail=f"Máximo {rec.MAX_DIAS} días por solicitud.")
    pedido = datetime.now(timezone.utc)
    ordenes = rec.encolar(db, device.id, payload.desde, payload.hasta)
    await db.commit()
    return {"ok": True, "ordenes": ordenes, "pedido_at": pedido.isoformat(),
            "mensaje": "Solicitud enviada; el reloj sube las checadas en su siguiente conexión (segundos a minutos)."}


@router.get("/{device_id}/recuperar-checadas/estado")
async def recover_punches_status(
    device_id: uuid.UUID,
    desde: date = Query(...),
    hasta: date = Query(...),
    pedido_at: datetime = Query(...),
    db: AsyncSession = Depends(get_db),
    current_user: UserProfile = Depends(require_permission("devices", "read")),
):
    """Cuántas órdenes de consulta ya contestó el reloj y cuántas checadas nuevas llegaron del rango."""
    from app.core.hoy import MX
    from app.models.attendance import AttendanceLog

    ini = datetime.combine(desde, datetime.min.time(), tzinfo=MX)
    fin = datetime.combine(hasta + timedelta(days=1), datetime.min.time(), tzinfo=MX)
    cmds = (await db.execute(select(DeviceCommand.state).where(
        DeviceCommand.device_id == device_id, DeviceCommand.cmd_text.like("DATA QUERY ATTLOG %"),
        DeviceCommand.created_at >= pedido_at - timedelta(seconds=5)))).scalars().all()
    rango = [AttendanceLog.device_id == device_id, AttendanceLog.punch_time >= ini, AttendanceLog.punch_time < fin]
    total = (await db.execute(select(func.count()).select_from(AttendanceLog).where(*rango))).scalar_one()
    nuevas = (await db.execute(select(func.count()).select_from(AttendanceLog).where(
        *rango, AttendanceLog.created_at >= pedido_at))).scalar_one()
    return {"ordenes": len(cmds), "contestadas": sum(1 for c in cmds if c == CommandState.CONFIRMED),
            "checadas_en_rango": total, "nuevas": nuevas}

