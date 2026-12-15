"""
Enrolamiento de huellas en los relojes (protocolo ADMS/PUSH).

Flujo real del reloj (verificado en PROTOCOLO_ADMS_CRUDO.md):
  1. El servidor encola `ENROLL_FP PIN=.. FID=..`; el reloj lo recoge en su siguiente consulta (~20 s).
  2. El trabajador pone el dedo 3 veces; el reloj responde `Return=0` si las 3 capturas coinciden
     o un código distinto de 0 si la rechaza (no coincide, cancelación, tiempo agotado...).
  3. El reloj sube la plantilla por OPERLOG (`FP PIN=.. FID=.. Size=..`).
El firmware NO envía un porcentaje de calidad: la única prueba objetiva de que la huella sirve es que
el reloj la acepte y que el trabajador la use para checar (ATTLOG con modo de verificación huella).
"""
from __future__ import annotations

import re
import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional, Tuple

from sqlalchemy import inspect, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.attendance import AttendanceLog
from app.models.command import CommandState, DeviceCommand
from app.models.device import Device
from app.models.fingerprint import Fingerprint
from app.models.user import BiometricUser

VERIFY_FINGERPRINT = 1
ENROLL_ACTIVE_WINDOW = timedelta(minutes=3)  # una orden sin respuesta después de esto se considera perdida
SENT_TIMEOUT = timedelta(minutes=2)          # tiempo máximo esperando que el trabajador ponga el dedo

# Columnas propias del reloj / técnicas que NO se copian al dar de alta a la persona en otro reloj.
_NOT_COPIED = {"id", "device_id", "created_at", "updated_at"}

_CMD_RE = re.compile(r"PIN=(?P<pin>[^\t]+)\tFID=(?P<fid>\d+)")


def userinfo_command(u: BiometricUser) -> str:
    """Única forma de construir el alta/actualización del usuario en el reloj."""
    nombre = u.nombre_reloj or u.name or ""
    return (
        f"DATA UPDATE USERINFO PIN={u.pin}\tName={nombre}\tPri={u.priv or 0}\t"
        f"Passwd={u.passwd or ''}\tCard={u.card or ''}\tGrp={u.group_no or 1}\tTZ={u.tz_mask or '0001000000000000'}"
    )


async def ensure_user_on_device(db: AsyncSession, pin: str, device_id: uuid.UUID) -> Tuple[BiometricUser, bool]:
    """
    Devuelve el registro del trabajador en ese reloj. Si no existe, lo crea COPIANDO los datos de la
    persona de otro reloj (nombre, RFC, etc.) para no dejar registros "Usuario N" vacíos.
    Si existe pero quedó vacío (creado por una subida del reloj), lo completa.
    """
    rows = (await db.execute(select(BiometricUser).where(BiometricUser.pin == pin))).scalars().all()
    target = next((r for r in rows if r.device_id == device_id), None)
    source = next((r for r in sorted(rows, key=lambda r: (not r.is_active, not r.nombres)) if r is not target and (r.nombres or r.nombre_reloj)), None)
    cols = [c.key for c in inspect(BiometricUser).mapper.column_attrs if c.key not in _NOT_COPIED]

    if target is None:
        target = BiometricUser(id=uuid.uuid4(), device_id=device_id, pin=pin, name=f"Usuario {pin}")
        if source is not None:
            for k in cols:
                setattr(target, k, getattr(source, k))
        target.is_active = True
        db.add(target)
        await db.flush()
        return target, True

    if source is not None and not target.nombres and not target.nombre_reloj:
        for k in cols:
            if getattr(target, k) in (None, "", f"Usuario {pin}") and getattr(source, k) not in (None, ""):
                setattr(target, k, getattr(source, k))
    return target, False


async def active_enroll_on_device(db: AsyncSession, device_id: uuid.UUID) -> Optional[DeviceCommand]:
    """
    Orden de enrolamiento VIGENTE en ese reloj (en cola reciente o esperando el dedo). Las que quedaron
    colgadas se cancelan para que el reloj no inicie después una captura que ya nadie espera.
    """
    now = datetime.now(timezone.utc)
    rows = (await db.execute(
        select(DeviceCommand).where(
            DeviceCommand.device_id == device_id,
            DeviceCommand.cmd_text.like("ENROLL_FP %"),
            DeviceCommand.state.in_([CommandState.PENDING, CommandState.SENT]),
        ).order_by(DeviceCommand.created_at.desc())
    )).scalars().all()
    active = None
    for c in rows:
        vigente = (c.state == CommandState.PENDING and now - c.created_at < ENROLL_ACTIVE_WINDOW) or (
            c.state == CommandState.SENT and c.sent_at is not None and now - c.sent_at < SENT_TIMEOUT
        )
        if vigente and active is None:
            active = c
        elif not vigente:
            c.state = CommandState.FAILED
            c.response_payload = "Cancelada: sin respuesta del reloj; reemplazada por una nueva orden."
    return active


def parse_enroll_command(cmd_text: str) -> Tuple[Optional[str], Optional[int]]:
    m = _CMD_RE.search(cmd_text or "")
    return (m.group("pin"), int(m.group("fid"))) if m else (None, None)


def return_code_message(code: Optional[int]) -> str:
    if code is None:
        return "Orden cancelada: el reloj no respondió a tiempo."
    if code == 0:
        return "El reloj aceptó la huella (las 3 capturas coincidieron)."
    return (
        f"El reloj NO guardó la huella (código {code}). Suele ocurrir cuando las 3 capturas no coinciden, "
        "el dedo está seco o mal colocado, se canceló en el reloj o se agotó el tiempo. Vuelve a intentarlo."
    )


async def enroll_status(db: AsyncSession, cmd: DeviceCommand) -> dict:
    """Estado en vivo de una orden de enrolamiento, de la cola hasta la verificación con checada."""
    pin, fid = parse_enroll_command(cmd.cmd_text)
    device = await db.get(Device, cmd.device_id)
    now = datetime.now(timezone.utc)
    online = getattr(getattr(device, "status", None), "value", getattr(device, "status", None)) == "online"

    plantilla = None
    fp = None if cmd.return_code not in (None, 0) else (await db.execute(
        select(Fingerprint).join(BiometricUser, BiometricUser.id == Fingerprint.biometric_user_id).where(
            BiometricUser.device_id == cmd.device_id, BiometricUser.pin == pin, Fingerprint.fid == fid,
            Fingerprint.updated_at >= cmd.created_at,
        )
    )).scalar_one_or_none()
    if fp is not None:
        plantilla = {"tamano_bytes": fp.size, "recibida_en": fp.updated_at}

    verificacion = None
    if plantilla:
        log = (await db.execute(
            select(AttendanceLog).where(
                AttendanceLog.device_id == cmd.device_id, AttendanceLog.pin == pin,
                AttendanceLog.verify_mode == VERIFY_FINGERPRINT, AttendanceLog.created_at >= fp.updated_at,
                AttendanceLog.is_manual.is_(False),
            ).order_by(AttendanceLog.created_at.asc()).limit(1)
        )).scalar_one_or_none()
        if log is not None:
            verificacion = {"checada_en": log.created_at}

    state = cmd.state.value if hasattr(cmd.state, "value") else str(cmd.state)
    if state == "pending":
        etapa = "en_cola"
        mensaje = ("Orden en cola. El reloj la recoge en su siguiente consulta (cada ~20 s)." if online
                   else "El reloj está FUERA DE LÍNEA: la orden se enviará cuando vuelva a conectarse.")
    elif state == "sent":
        if cmd.sent_at and now - cmd.sent_at > SENT_TIMEOUT:
            etapa, mensaje = "sin_respuesta", "El reloj recibió la orden pero no respondió. Revisa el reloj y vuelve a intentarlo."
        else:
            etapa, mensaje = "en_reloj", "El reloj ya está esperando: pon el dedo 3 veces en el sensor."
    elif cmd.return_code == 0:
        if verificacion:
            etapa, mensaje = "verificada", "Huella aceptada y comprobada: el trabajador ya checó con huella en este reloj."
        elif plantilla:
            etapa, mensaje = "aceptada", "Huella aceptada y guardada. Pide al trabajador que cheque una vez para comprobarla."
        else:
            etapa, mensaje = "aceptada_sin_plantilla", "El reloj aceptó la huella; esperando que suba la plantilla…"
    else:
        etapa, mensaje = "rechazada", return_code_message(cmd.return_code)

    return {
        "command_id": cmd.id,
        "pin": pin,
        "fid": fid,
        "device_id": cmd.device_id,
        "reloj": device.alias if device else None,
        "reloj_en_linea": online,
        "etapa": etapa,
        "mensaje": mensaje,
        "codigo_reloj": cmd.return_code,
        "creada_en": cmd.created_at,
        "enviada_en": cmd.sent_at,
        "respondida_en": cmd.confirmed_at,
        "plantilla": plantilla,
        "verificacion": verificacion,
    }
