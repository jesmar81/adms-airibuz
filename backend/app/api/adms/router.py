import logging
import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.adms.command_builder import parse_devicecmd_response
from app.api.adms.handshake import build_handshake_response
from app.api.adms.parser import (
    parse_attlog,
    parse_info_string,
    parse_operlog,
)
from app.core.config import settings
from app.core.crypto import encrypt_template
from app.core.red import es_ip_de_red
from app.core.database import get_async_session
from app.core.redis import publish_attendance_event, publish_biometric_event
from app.models.attendance import AttendanceLog
from app.models.command import CommandState, DeviceCommand
from app.models.device import Device, DeviceStatus
from app.models.fingerprint import Fingerprint
from app.models.user import BiometricUser

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/iclock", tags=["ADMS Engine"])


def _extract_client_ip(request: Request) -> Optional[str]:
    """Extrae la IP real de la terminal considerando headers de proxy Nginx (X-Real-IP, X-Forwarded-For)."""
    ip = request.headers.get("x-real-ip")
    if ip and ip.strip():
        return ip.strip()
    xff = request.headers.get("x-forwarded-for")
    if xff and xff.strip():
        return xff.split(",")[0].strip()
    if request.client and request.client.host:
        return request.client.host.strip()
    return None


async def _get_or_create_device(
    db: AsyncSession, sn: str, client_ip: Optional[str] = None
) -> Device:
    """Busca o registra un dispositivo ZKTeco. Nuevos dispositivos entran a cuarentena y dispositivos en lista negra son rechazados."""
    stmt = select(Device).where(Device.sn == sn)
    res = await db.execute(stmt)
    device = res.scalar_one_or_none()

    now_utc = datetime.now(timezone.utc)
    if device is None:
        device = Device(
            id=uuid.uuid4(),
            sn=sn,
            alias=f"Reloj Nuevo ({sn})",
            ip_address=client_ip,
            timezone=settings.ADMS_DEFAULT_TIMEZONE,
            status=DeviceStatus.OFFLINE,
            authorization_status="pending",
            last_seen=now_utc,
        )
        db.add(device)
        await db.commit()
        await db.refresh(device)
        logger.warning(
            f"[SEGURIDAD ADMS] Nuevo reloj checador detectado en CUARENTENA: SN={sn}, IP={client_ip}. "
            f"Requiere aprobación explícita de un administrador para operar."
        )
    else:
        # Reloj autorizado con IP fija: si su SN llega desde otra IP, es otro equipo haciéndose pasar por él.
        if (device.authorization_status == "authorized" and device.ip_permitida
                and client_ip != device.ip_permitida):
            device.rechazos_ip = (device.rechazos_ip or 0) + 1
            device.ultimo_rechazo_ip = client_ip
            device.ultimo_rechazo_at = now_utc
            await db.commit()
            logger.warning(
                f"[SEGURIDAD ADMS] Petición RECHAZADA: SN={sn} llegó desde IP={client_ip}, "
                f"pero ese reloj solo se acepta desde {device.ip_permitida}. Posible suplantación."
            )
            raise HTTPException(status_code=403, detail="ACCESO DENEGADO: IP no permitida para este reloj.")

        device.last_seen = now_utc
        # Actualizar la IP si cambió y no es una IP interna del bridge docker (172.x o 127.x)
        if es_ip_de_red(client_ip):
            if device.ip_address != client_ip:
                device.ip_address = client_ip
        elif client_ip and not device.ip_address:
            device.ip_address = client_ip

        # Si está en LISTA NEGRA: denegar inmediatamente
        if device.authorization_status == "blocked":
            device.status = DeviceStatus.OFFLINE
            await db.commit()
            logger.warning(
                f"[SEGURIDAD ADMS] Petición RECHAZADA. Terminal en LISTA NEGRA: SN={sn}, IP={client_ip}, Razón={device.blocked_reason}"
            )
            raise HTTPException(
                status_code=403,
                detail=f"DISPOSITIVO EN LISTA NEGRA: El reloj con SN={sn} ha sido bloqueado por el administrador. Acceso denegado.",
            )

        if device.authorization_status == "authorized":
            device.status = DeviceStatus.ONLINE
        else:
            device.status = DeviceStatus.OFFLINE

        await db.commit()

    return device


@router.get("/cdata")
async def handle_cdata_get(
    request: Request,
    sn: str = Query(..., alias="SN", description="Número de serie del reloj"),
    options: Optional[str] = Query(None, description="Directiva options=all"),
    pushver: Optional[str] = Query(None, description="Versión de firmware PUSH"),
    language: Optional[str] = Query(None, description="Idioma del terminal"),
    db: AsyncSession = Depends(get_async_session),
):
    """
    Endpoint 1: Handshake Inicial ADMS (GET /iclock/cdata?SN=...&options=all).
    Registra el reloj como 'online' si está autorizado y responde con las directivas de configuración forzando TimeZone=-06:00.
    """
    client_ip = _extract_client_ip(request)
    device = await _get_or_create_device(db, sn, client_ip=client_ip)

    if device.authorization_status != "authorized":
        logger.warning(f"[SEGURIDAD ADMS] Handshake DENEGADO a terminal en cuarentena: SN={sn}")
        return Response(
            content="ERROR: DISPOSITIVO EN CUARENTENA. Requiere aprobación previa de un administrador en el sistema ADMS.\n",
            status_code=403,
            media_type="text/plain",
        )

    if pushver and device.pushver != pushver:
        device.pushver = pushver
        await db.commit()

    # Al (re)conectarse el reloj pudo haber reiniciado: con la pila agotada vuelve a 1970.
    from app.services.clock_sync import queue_time_sync
    await queue_time_sync(db, device.id)
    await db.commit()

    return build_handshake_response(sn=sn, timezone_offset="-06:00")


@router.post("/cdata")
async def handle_cdata_post(
    request: Request,
    sn: str = Query(..., alias="SN", description="Número de serie del reloj"),
    table: str = Query(..., description="Tabla ADMS a sincronizar: ATTLOG o OPERLOG"),
    stamp: Optional[str] = Query(None, alias="Stamp"),
    op_stamp: Optional[str] = Query(None, alias="OpStamp"),
    db: AsyncSession = Depends(get_async_session),
):
    """
    Endpoint 2 y 3: Carga de Asistencias (ATTLOG) y Usuarios/Huellas (OPERLOG).
    Garantiza idempotencia estricta en inserciones concurrentes y cifra plantillas TMP con AES-256-GCM.
    """
    client_ip = _extract_client_ip(request)
    device = await _get_or_create_device(db, sn, client_ip=client_ip)

    if device.authorization_status != "authorized":
        logger.warning(f"[SEGURIDAD ADMS] Subida de datos DENEGADA para terminal no autorizada: SN={sn}, table={table}")
        return Response(
            content="ERROR: DISPOSITIVO NO AUTORIZADO. En cuarentena o lista negra.\n",
            status_code=403,
            media_type="text/plain",
        )

    raw_body_bytes = await request.body()
    try:
        body_text = raw_body_bytes.decode("utf-8")
    except UnicodeDecodeError:
        body_text = raw_body_bytes.decode("latin-1", errors="replace")

    table_upper = table.upper().strip()

    # --------------------------------------------------------------------------
    # TABLA ATTLOG: Registro de Asistencias
    # --------------------------------------------------------------------------
    if table_upper == "ATTLOG":
        records = parse_attlog(body_text)
        device_tz_str = device.timezone or settings.ADMS_DEFAULT_TIMEZONE
        try:
            local_tz = ZoneInfo(device_tz_str)
        except Exception:
            local_tz = ZoneInfo("America/Mexico_City")

        inserted_count = 0
        for rec in records:
            # Convertir hora local del terminal a UTC con timezone consciente
            dt_local = rec.punch_time.replace(tzinfo=local_tz)
            dt_utc = dt_local.astimezone(timezone.utc)
            if dt_local.year < 2020 or dt_utc > datetime.now(timezone.utc) + timedelta(days=1):
                # Se guarda tal cual (registro inmutable); la pre-nómina lo reporta como pendiente.
                logger.warning(f"Reloj {device.sn} con hora incorrecta: checada PIN={rec.pin} fechada {rec.punch_time}")
                from app.services.clock_sync import queue_time_sync
                await queue_time_sync(db, device.id)

            # Inserción idempotente estricta con ON CONFLICT DO NOTHING
            stmt = (
                insert(AttendanceLog)
                .values(
                    id=uuid.uuid4(),
                    device_id=device.id,
                    pin=rec.pin,
                    punch_time=dt_utc,
                    status=rec.status,
                    verify_mode=rec.verify_mode,
                    workcode=rec.workcode,
                    raw_line=rec.raw_line,
                    processed=False,
                    created_at=datetime.now(timezone.utc),
                )
                .on_conflict_do_nothing(index_elements=["device_id", "pin", "punch_time"])
                .returning(AttendanceLog.id)
            )
            res = await db.execute(stmt)
            inserted_id = res.scalar_one_or_none()

            if inserted_id:
                inserted_count += 1
                # Publicar evento push a Redis para WebSocket feed en vivo
                punch_event_data = {
                    "id": str(inserted_id),
                    "pin": rec.pin,
                    "punch_time": dt_utc.isoformat(),
                    "status": rec.status,
                    "verify_mode": rec.verify_mode,
                    "device_alias": device.alias or device.sn,
                }
                await publish_attendance_event(punch_event_data)

                # Disparar tarea Celery asíncrona para consolidación de jornada
                try:
                    from app.workers.celery_app import celery_app
                    celery_app.send_task("process_punch", args=[str(inserted_id)])
                except Exception as e:
                    logger.debug(f"Celery task dispatch skipped: {e}")

        await db.commit()
        logger.info(f"ATTLOG procesado para SN={sn}: {len(records)} checadas ({inserted_count} nuevas).")
        return Response(content="OK\n", media_type="text/plain")

    # --------------------------------------------------------------------------
    # TABLA OPERLOG: Carga de Usuarios (USER) y Plantillas Biométricas (FP)
    # --------------------------------------------------------------------------
    elif table_upper == "OPERLOG":
        users, fingerprints = parse_operlog(body_text)

        # 1. Procesar Usuarios
        for u in users:
            # Separar nombres para nuevos registros si vienen del reloj checador
            clean_name = (u.name or "").strip()
            words = [w for w in clean_name.split() if w]
            nom, pat, mat = "", "", ""
            if len(words) == 1:
                nom = words[0]
            elif len(words) == 2:
                nom, pat = words[0], words[1]
            elif len(words) == 3:
                nom, pat, mat = words[0], words[1], words[2]
            elif len(words) == 4:
                nom, pat, mat = f"{words[0]} {words[1]}", words[2], words[3]
            elif len(words) > 4:
                nom, pat, mat = " ".join(words[:-2]), words[-2], words[-1]

            stmt_user = (
                insert(BiometricUser)
                .values(
                    id=uuid.uuid4(),
                    device_id=device.id,
                    pin=u.pin,
                    name=clean_name,
                    nombre_reloj=clean_name,
                    nombres=nom or None,
                    apellido_paterno=pat or None,
                    apellido_materno=mat or None,
                    priv=u.priv,
                    passwd=u.passwd,
                    card=u.card,
                    group_no=u.group_no,
                    tz_mask=u.tz_mask,
                    is_active=True,
                    created_at=datetime.now(timezone.utc),
                    updated_at=datetime.now(timezone.utc),
                )
                .on_conflict_do_update(
                    index_elements=["device_id", "pin"],
                    set_={
                        "name": clean_name,
                        "nombre_reloj": clean_name,
                        "priv": u.priv,
                        "passwd": u.passwd,
                        "card": u.card,
                        "group_no": u.group_no,
                        "tz_mask": u.tz_mask,
                        "is_active": True,
                        "updated_at": datetime.now(timezone.utc),
                    },
                )
            )
            await db.execute(stmt_user)

        await db.commit()

        # 2. Procesar Huellas Dactilares (Cifrado AES-256-GCM obligatorio)
        for fp in fingerprints:
            # Obtener el biometric_user correspondiente
            stmt_find_user = select(BiometricUser).where(
                BiometricUser.device_id == device.id,
                BiometricUser.pin == fp.pin,
            )
            res_user = await db.execute(stmt_find_user)
            b_user = res_user.scalar_one_or_none()

            if not b_user:
                # Persona enrolada en un reloj distinto al suyo: se copia su ficha (no un "Usuario N" vacío)
                from app.services.enrollment import ensure_user_on_device
                b_user, _ = await ensure_user_on_device(db, fp.pin, device.id)
                await db.commit()

            encrypted_template = encrypt_template(fp.tmp)

            stmt_fp = (
                insert(Fingerprint)
                .values(
                    id=uuid.uuid4(),
                    biometric_user_id=b_user.id,
                    fid=fp.fid,
                    size=fp.size,
                    valid=fp.valid,
                    template_encrypted=encrypted_template,
                    created_at=datetime.now(timezone.utc),
                    updated_at=datetime.now(timezone.utc),
                )
                .on_conflict_do_update(
                    index_elements=["biometric_user_id", "fid"],
                    set_={
                        "size": fp.size,
                        "valid": fp.valid,
                        "template_encrypted": encrypted_template,
                        "updated_at": datetime.now(timezone.utc),
                    },
                )
            )
            await db.execute(stmt_fp)

        await db.commit()
        logger.info(
            f"OPERLOG procesado para SN={sn}: {len(users)} usuarios, {len(fingerprints)} huellas cifradas."
        )

        # Notificar en tiempo real vía WebSocket a la UI de React
        if users:
            try:
                await publish_biometric_event("USERS_SYNCED", {"count": len(users), "device_sn": sn})
            except Exception as e:
                logger.debug(f"Error emitiendo USERS_SYNCED: {e}")

        for fp in fingerprints:
            try:
                await publish_biometric_event(
                    "FINGERPRINT_ENROLLED",
                    {"pin": fp.pin, "fid": fp.fid, "device_sn": sn, "valid": fp.valid},
                )
            except Exception as e:
                logger.debug(f"Error emitiendo FINGERPRINT_ENROLLED: {e}")

        return Response(content="OK\n", media_type="text/plain")

    # Otras tablas
    return Response(content="OK\n", media_type="text/plain")


@router.get("/getrequest")
async def handle_getrequest(
    request: Request,
    sn: str = Query(..., alias="SN", description="Número de serie del reloj"),
    info: Optional[str] = Query(None, alias="INFO", description="Telemetría de hardware del terminal"),
    db: AsyncSession = Depends(get_async_session),
):
    """
    Endpoint 4: Sondeo Periódico de Comandos y Telemetría de Hardware (GET /iclock/getrequest).
    Actualiza contadores de usuarios/huellas/transacciones y despacha comandos pendientes C:<ID>:<CMD>.
    """
    client_ip = _extract_client_ip(request)
    device = await _get_or_create_device(db, sn, client_ip=client_ip)

    if device.authorization_status != "authorized":
        return Response(
            content="ERROR: DISPOSITIVO NO AUTORIZADO\n",
            status_code=403,
            media_type="text/plain",
        )

    # Actualizar telemetría de hardware si viene el parámetro INFO
    if info:
        info_record = parse_info_string(info)
        if info_record:
            device.pushver = info_record.pushver
            device.user_count = info_record.user_count
            device.fp_count = info_record.fp_count
            device.txn_count = info_record.txn_count
            if info_record.ip_address:
                device.ip_address = info_record.ip_address
            await db.commit()

    from app.services.clock_sync import fill_time_sync, is_time_sync, queue_daily_sync_if_due
    if await queue_daily_sync_if_due(db, device.id):
        await db.commit()

    # Buscar el comando más antiguo pendiente para este reloj
    stmt_cmd = (
        select(DeviceCommand)
        .where(
            DeviceCommand.device_id == device.id,
            DeviceCommand.state == CommandState.PENDING,
        )
        .order_by(DeviceCommand.cmd_id.asc())
        .limit(1)
    )
    res_cmd = await db.execute(stmt_cmd)
    pending_cmd = res_cmd.scalar_one_or_none()

    if pending_cmd:
        if is_time_sync(pending_cmd.cmd_text):
            fill_time_sync(pending_cmd, device.timezone)  # hora de este instante, no de cuando se encoló
        pending_cmd.state = CommandState.SENT
        pending_cmd.sent_at = datetime.now(timezone.utc)
        await db.commit()

        directive = f"C:{pending_cmd.cmd_id}:{pending_cmd.cmd_text}\n"
        logger.info(f"Comando despachado a SN={sn}: {directive.strip()}")
        return Response(content=directive, media_type="text/plain")

    return Response(content="OK\n", media_type="text/plain")


@router.post("/devicecmd")
async def handle_devicecmd_post(
    request: Request,
    sn: str = Query(..., alias="SN", description="Número de serie del reloj"),
    db: AsyncSession = Depends(get_async_session),
):
    """
    Endpoint 5: Confirmación de Ejecución de Comandos (POST /iclock/devicecmd?SN=...).
    Procesa ID=<ID>&Return=<Return>&CMD=<CMD>, actualiza el estado del comando y metadatos de hardware.
    """
    client_ip = _extract_client_ip(request)
    device = await _get_or_create_device(db, sn, client_ip=client_ip)

    if device.authorization_status != "authorized":
        return Response(
            content="ERROR: DISPOSITIVO NO AUTORIZADO\n",
            status_code=403,
            media_type="text/plain",
        )

    raw_body_bytes = await request.body()
    try:
        body_text = raw_body_bytes.decode("utf-8")
    except UnicodeDecodeError:
        body_text = raw_body_bytes.decode("latin-1", errors="replace")

    confirmation = parse_devicecmd_response(body_text)
    if confirmation:
        stmt_cmd = select(DeviceCommand).where(
            DeviceCommand.device_id == device.id,
            DeviceCommand.cmd_id == confirmation.cmd_id,
        )
        res_cmd = await db.execute(stmt_cmd)
        cmd_obj = res_cmd.scalar_one_or_none()

        if cmd_obj:
            cmd_obj.return_code = confirmation.return_code
            cmd_obj.confirmed_at = datetime.now(timezone.utc)
            cmd_obj.response_payload = confirmation.raw_payload
            cmd_obj.state = CommandState.CONFIRMED if confirmation.is_success else CommandState.FAILED

            # Si el comando fue INFO, enriquecer los atributos de hardware en la tabla devices
            if confirmation.cmd_name == "INFO" and confirmation.extra_params:
                params = confirmation.extra_params
                if "~DeviceName" in params:
                    device.device_name = params["~DeviceName"]
                if "MAC" in params:
                    device.mac = params["MAC"]
                if "FWVersion" in params:
                    device.firmware = params["FWVersion"]
                if "PushVersion" in params:
                    device.pushver = params["PushVersion"]
                if "UserCount" in params and params["UserCount"].isdigit():
                    device.user_count = int(params["UserCount"])
                if "FPCount" in params and params["FPCount"].isdigit():
                    device.fp_count = int(params["FPCount"])
                if "TransactionCount" in params and params["TransactionCount"].isdigit():
                    device.txn_count = int(params["TransactionCount"])

            await db.commit()
            logger.info(
                f"Comando ID={confirmation.cmd_id} confirmado para SN={sn}: Return={confirmation.return_code}"
            )

            # Notificar si fue un comando de enrolamiento
            if confirmation.cmd_name == "ENROLL_FP":
                try:
                    await publish_biometric_event(
                        "ENROLL_COMMAND_CONFIRMED",
                        {
                            "cmd_id": confirmation.cmd_id,
                            "return_code": confirmation.return_code,
                            "device_sn": sn,
                            "is_success": confirmation.is_success,
                        },
                    )
                except Exception as e:
                    logger.debug(f"Error emitiendo ENROLL_COMMAND_CONFIRMED: {e}")

    return Response(content="OK\n", media_type="text/plain")
