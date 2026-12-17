import base64
import logging
import uuid
from datetime import date, datetime
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, Response, status, File, UploadFile
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

logger = logging.getLogger(__name__)

from app.api.deps import get_current_user, get_optional_current_user, get_db, require_permission
from app.models.command import CommandState, DeviceCommand
from app.models.device import Device
from app.models.fingerprint import Fingerprint
from app.models.user import BiometricUser
from app.services.enrollment import userinfo_command
from app.models.shift import UserShift, Shift
from app.schemas.auth import UserProfile
from app.schemas.command import DeviceCommandResponse
from app.schemas.user import (
    BiometricUserCreate,
    BiometricUserResponse,
    BiometricUserUpdate,
    FingerprintEnrollRequest,
    UserImportRequest,
    UserImportResponse,
    UserImportResultItem,
    UserImportRow,
)
from app.core.hoy import hoy_mx

router = APIRouter(prefix="/users", tags=["Personal y Enrolamiento"])


MOTIVOS_BAJA_IMSS = {
    1: "1 - Término de contrato",
    2: "2 - Separación voluntaria",
    3: "3 - Abandono de empleo",
    4: "4 - Defunción",
    5: "5 - Clausura",
    6: "6 - Otras",
    7: "7 - Ausentismo",
    8: "8 - Rescisión de contrato",
    9: "9 - Jubilación",
    10: "10 - Pensión",
}


def mask_sensitive_user_data(data: dict, current_user: UserProfile) -> dict:
    """Enmascara o restringe campos confidenciales si el usuario no tiene permisos salariales/fiscales."""
    can_view = (
        current_user.is_superadmin
        or current_user.can_view_sensitive
        or current_user.role in ["superadmin", "admin", "rh"]
    )
    if can_view:
        return data

    res = dict(data)
    res["salario_diario"] = None
    res["salario_diario_cotizacion"] = None
    res["fecha_ultimo_cambio_salario"] = None

    if res.get("curp") and len(str(res["curp"])) >= 6:
        c = str(res["curp"])
        res["curp"] = f"{c[:4]}********{c[-2:]}"
    if res.get("rfc") and len(str(res["rfc"])) >= 6:
        r = str(res["rfc"])
        res["rfc"] = f"{r[:4]}******{r[-2:]}"
    if res.get("nss_imss") and len(str(res["nss_imss"])) >= 4:
        n = str(res["nss_imss"])
        res["nss_imss"] = f"***-**-{n[-4:]}"

    return res


@router.get("", response_model=dict)
async def list_users(
    device_id: Optional[uuid.UUID] = Query(None),
    search: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    current_user: UserProfile = Depends(require_permission("employees", "read")),
):
    """Consulta paginada de usuarios biométricos registrados con filtros por terminal y campos de México."""
    offset = (page - 1) * limit
    stmt = (
        select(BiometricUser)
        .options(
            selectinload(BiometricUser.fingerprints),
            selectinload(BiometricUser.user_shifts).selectinload(UserShift.shift),
        )
        .order_by(BiometricUser.pin.asc())
        .offset(offset)
        .limit(limit)
    )
    count_stmt = select(func.count(BiometricUser.id))

    if device_id:
        stmt = stmt.where(BiometricUser.device_id == device_id)
        count_stmt = count_stmt.where(BiometricUser.device_id == device_id)
    if search:
        pattern = f"%{search}%"
        filter_expr = (
            (BiometricUser.name.ilike(pattern))
            | (BiometricUser.nombre_reloj.ilike(pattern))
            | (BiometricUser.nombres.ilike(pattern))
            | (BiometricUser.apellido_paterno.ilike(pattern))
            | (BiometricUser.apellido_materno.ilike(pattern))
            | (BiometricUser.pin.ilike(pattern))
            | (BiometricUser.numero_trabajador.ilike(pattern))
            | (BiometricUser.curp.ilike(pattern))
            | (BiometricUser.rfc.ilike(pattern))
            | (BiometricUser.nss_imss.ilike(pattern))
        )
        stmt = stmt.where(filter_expr)
        count_stmt = count_stmt.where(filter_expr)

    total_res = await db.execute(count_stmt)
    total = total_res.scalar() or 0

    users_res = await db.execute(stmt)
    users = users_res.scalars().all()

    items = []
    from datetime import date as dt_date
    today = hoy_mx()

    for u in users:
        enrolled_fids = [f.fid for f in u.fingerprints]
        active_shift = None
        if hasattr(u, "user_shifts") and u.user_shifts:
            for us in u.user_shifts:
                if us.shift and (us.end_date is None or us.end_date >= today):
                    active_shift = us.shift
                    break

        user_data = {
            "id": u.id,
            "device_id": u.device_id,
            "pin": u.pin,
            "name": u.name,
            "nombre_reloj": u.nombre_reloj or u.name,
            "priv": u.priv,
            "passwd": u.passwd,
            "card": u.card,
            "group_no": u.group_no,
            "tz_mask": u.tz_mask,
            "is_active": u.is_active,
            "photo": u.photo,
            "shift_id": str(active_shift.id) if active_shift else None,
            "shift_name": active_shift.nombre if active_shift else "Turno General",
            "numero_trabajador": u.numero_trabajador,
            "nombres": u.nombres,
            "apellido_paterno": u.apellido_paterno,
            "apellido_materno": u.apellido_materno,
            "curp": u.curp,
            "rfc": u.rfc,
            "puesto": u.puesto,
            "nss_imss": u.nss_imss,
            "fecha_nacimiento": u.fecha_nacimiento,
            "fecha_alta": u.fecha_alta,
            "fecha_baja": u.fecha_baja,
            "motivo_baja": u.motivo_baja,
            "motivo_baja_label": MOTIVOS_BAJA_IMSS.get(u.motivo_baja) if u.motivo_baja else None,
            "direccion_calle": u.direccion_calle,
            "colonia": u.colonia,
            "codigo_postal": u.codigo_postal,
            "municipio_alcaldia": u.municipio_alcaldia,
            "estado": u.estado,
            "salario_diario": u.salario_diario,
            "salario_diario_cotizacion": u.salario_diario_cotizacion,
            "fecha_ultimo_cambio_salario": u.fecha_ultimo_cambio_salario,
            "created_at": u.created_at,
            "updated_at": u.updated_at,
            "fingerprints_count": len(enrolled_fids),
            "enrolled_fids": enrolled_fids,
        }
        items.append(mask_sensitive_user_data(user_data, current_user))

    return {"total": total, "page": page, "limit": limit, "items": items}


@router.post("", response_model=BiometricUserResponse, status_code=status.HTTP_201_CREATED)
async def create_user(
    payload: BiometricUserCreate,
    db: AsyncSession = Depends(get_db),
    current_user: UserProfile = Depends(require_permission("employees", "create")),
):
    """Crea un usuario en el backend con campos laborales de México y encola la orden DATA UPDATE USERINFO en el reloj."""
    stmt_device = select(Device).where(Device.id == payload.device_id)
    res_device = await db.execute(stmt_device)
    device = res_device.scalar_one_or_none()
    if not device:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Terminal especificada no existe")

    # Verificar PIN único en el reloj
    stmt_existing = select(BiometricUser).where(
        BiometricUser.device_id == payload.device_id, BiometricUser.pin == payload.pin
    )
    res_existing = await db.execute(stmt_existing)
    if res_existing.scalar_one_or_none():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="El PIN ya existe en este dispositivo")

    clock_name = payload.nombre_reloj.strip().upper() if (payload.nombre_reloj and payload.nombre_reloj.strip()) else None
    if not clock_name:
        if payload.nombres:
            parts = [payload.nombres.strip(), (payload.apellido_paterno or "").strip(), (payload.apellido_materno or "").strip()]
            clock_name = " ".join(p for p in parts if p).upper()
        else:
            clock_name = (payload.name or "").strip().upper()

    new_user = BiometricUser(
        id=uuid.uuid4(),
        device_id=payload.device_id,
        pin=payload.pin,
        name=clock_name,
        nombre_reloj=clock_name,
        priv=payload.priv,
        passwd=payload.passwd,
        card=payload.card,
        group_no=payload.group_no,
        tz_mask=payload.tz_mask,
        is_active=True,
        photo=payload.photo,
        numero_trabajador=payload.numero_trabajador or payload.pin,
        nombres=payload.nombres,
        apellido_paterno=payload.apellido_paterno,
        apellido_materno=payload.apellido_materno,
        curp=payload.curp.strip().upper() if payload.curp else None,
        rfc=payload.rfc.strip().upper() if payload.rfc else None,
        puesto=payload.puesto.strip() if payload.puesto else None,
        nss_imss=payload.nss_imss.strip() if payload.nss_imss else None,
        fecha_nacimiento=payload.fecha_nacimiento,
        fecha_alta=payload.fecha_alta,
        fecha_baja=payload.fecha_baja,
        motivo_baja=payload.motivo_baja,
        direccion_calle=payload.direccion_calle,
        colonia=payload.colonia,
        codigo_postal=payload.codigo_postal,
        municipio_alcaldia=payload.municipio_alcaldia,
        estado=payload.estado,
        salario_diario=payload.salario_diario,
        salario_diario_cotizacion=payload.salario_diario_cotizacion,
        fecha_ultimo_cambio_salario=payload.fecha_ultimo_cambio_salario,
    )
    db.add(new_user)

    # Encolar comando DATA UPDATE USERINFO
    cmd_text = userinfo_command(new_user)
    cmd = DeviceCommand(
        id=uuid.uuid4(),
        device_id=device.id,
        cmd_text=cmd_text,
        state=CommandState.PENDING,
    )
    db.add(cmd)

    # Si se incluye fotografía, encolar DATA UPDATE USERPIC para proyectarla en la pantalla del reloj
    if payload.photo:
        try:
            b64_str = payload.photo.split(",", 1)[1] if "," in payload.photo else payload.photo
            raw_len = len(base64.b64decode(b64_str))
            pic_cmd = DeviceCommand(
                id=uuid.uuid4(),
                device_id=device.id,
                cmd_text=f"DATA UPDATE USERPIC PIN={payload.pin}\tSize={raw_len}\tContent={b64_str}",
                state=CommandState.PENDING,
            )
            db.add(pic_cmd)
        except Exception as e:
            logger.warning(f"Error procesando foto para reloj checador en create_user: {e}")

    await db.commit()
    
    stmt_reload = select(BiometricUser).options(selectinload(BiometricUser.fingerprints)).where(BiometricUser.id == new_user.id)
    res_reload = await db.execute(stmt_reload)
    u = res_reload.scalar_one()
    fids = [fp.fid for fp in u.fingerprints] if u.fingerprints else []

    return {
        "id": u.id,
        "device_id": u.device_id,
        "pin": u.pin,
        "name": u.name,
        "nombre_reloj": u.nombre_reloj or u.name,
        "priv": u.priv,
        "passwd": u.passwd,
        "card": u.card,
        "group_no": u.group_no,
        "tz_mask": u.tz_mask,
        "is_active": u.is_active,
        "photo": u.photo,
        "numero_trabajador": u.numero_trabajador,
        "nombres": u.nombres,
        "apellido_paterno": u.apellido_paterno,
        "apellido_materno": u.apellido_materno,
        "curp": u.curp,
        "rfc": u.rfc,
        "puesto": u.puesto,
        "nss_imss": u.nss_imss,
        "fecha_nacimiento": u.fecha_nacimiento,
        "fecha_alta": u.fecha_alta,
        "fecha_baja": u.fecha_baja,
        "motivo_baja": u.motivo_baja,
        "motivo_baja_label": MOTIVOS_BAJA_IMSS.get(u.motivo_baja) if u.motivo_baja else None,
        "direccion_calle": u.direccion_calle,
        "colonia": u.colonia,
        "codigo_postal": u.codigo_postal,
        "municipio_alcaldia": u.municipio_alcaldia,
        "estado": u.estado,
        "salario_diario": u.salario_diario,
        "salario_diario_cotizacion": u.salario_diario_cotizacion,
        "fecha_ultimo_cambio_salario": u.fecha_ultimo_cambio_salario,
        "created_at": u.created_at,
        "updated_at": u.updated_at,
        "fingerprints_count": len(fids),
        "enrolled_fids": fids,
    }


@router.put("/{user_id}", response_model=BiometricUserResponse)
@router.patch("/{user_id}", response_model=BiometricUserResponse)
async def update_user(
    user_id: uuid.UUID,
    payload: BiometricUserUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: UserProfile = Depends(require_permission("employees", "update")),
):
    """
    Actualiza datos de un usuario biométrico y sincroniza con la terminal SilkFP-100TA.
    """
    stmt = select(BiometricUser).where(BiometricUser.id == user_id)
    res = await db.execute(stmt)
    user = res.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Trabajador no encontrado")

    update_data = payload.model_dump(exclude_unset=True)

    if payload.nombre_reloj is not None and payload.nombre_reloj.strip():
        clock_name = payload.nombre_reloj.strip().upper()
        user.nombre_reloj = clock_name
        user.name = clock_name
    elif payload.nombres is not None or payload.apellido_paterno is not None or payload.apellido_materno is not None:
        nombres = payload.nombres if payload.nombres is not None else user.nombres
        pat = payload.apellido_paterno if payload.apellido_paterno is not None else user.apellido_paterno
        mat = payload.apellido_materno if payload.apellido_materno is not None else user.apellido_materno
        parts = [(nombres or "").strip(), (pat or "").strip(), (mat or "").strip()]
        clock_name = " ".join(p for p in parts if p).upper()
        user.nombre_reloj = clock_name
        user.name = clock_name

    for field, val in update_data.items():
        if field not in ("nombre_reloj", "name") and hasattr(user, field):
            setattr(user, field, val)

    # Asegurar sincronización
    if user.nombre_reloj:
        user.name = user.nombre_reloj
    elif user.name:
        user.nombre_reloj = user.name

    # Si se modificaron datos clave de la terminal, encolar DATA UPDATE USERINFO
    cmd_text = userinfo_command(user)
    cmd = DeviceCommand(
        id=uuid.uuid4(),
        device_id=user.device_id,
        cmd_text=cmd_text,
        state=CommandState.PENDING,
    )
    db.add(cmd)

    # Si se modificó la fotografía, actualizar o eliminar en el reloj checador
    if "photo" in update_data:
        if user.photo:
            try:
                b64_str = user.photo.split(",", 1)[1] if "," in user.photo else user.photo
                raw_len = len(base64.b64decode(b64_str))
                pic_cmd = DeviceCommand(
                    id=uuid.uuid4(),
                    device_id=user.device_id,
                    cmd_text=f"DATA UPDATE USERPIC PIN={user.pin}\tSize={raw_len}\tContent={b64_str}",
                    state=CommandState.PENDING,
                )
                db.add(pic_cmd)
            except Exception as e:
                logger.warning(f"Error procesando foto para reloj checador en update_user: {e}")
        else:
            pic_del_cmd = DeviceCommand(
                id=uuid.uuid4(),
                device_id=user.device_id,
                cmd_text=f"DATA DELETE USERPIC PIN={user.pin}",
                state=CommandState.PENDING,
            )
            db.add(pic_del_cmd)

    await db.commit()

    stmt_reload = select(BiometricUser).options(selectinload(BiometricUser.fingerprints)).where(BiometricUser.id == user.id)
    res_reload = await db.execute(stmt_reload)
    u = res_reload.scalar_one()
    fids = [fp.fid for fp in u.fingerprints] if u.fingerprints else []

    return {
        "id": u.id,
        "device_id": u.device_id,
        "pin": u.pin,
        "name": u.name,
        "nombre_reloj": u.nombre_reloj or u.name,
        "priv": u.priv,
        "passwd": u.passwd,
        "card": u.card,
        "group_no": u.group_no,
        "tz_mask": u.tz_mask,
        "is_active": u.is_active,
        "photo": u.photo,
        "numero_trabajador": u.numero_trabajador,
        "nombres": u.nombres,
        "apellido_paterno": u.apellido_paterno,
        "apellido_materno": u.apellido_materno,
        "curp": u.curp,
        "rfc": u.rfc,
        "puesto": u.puesto,
        "nss_imss": u.nss_imss,
        "fecha_nacimiento": u.fecha_nacimiento,
        "fecha_alta": u.fecha_alta,
        "fecha_baja": u.fecha_baja,
        "motivo_baja": u.motivo_baja,
        "motivo_baja_label": MOTIVOS_BAJA_IMSS.get(u.motivo_baja) if u.motivo_baja else None,
        "direccion_calle": u.direccion_calle,
        "colonia": u.colonia,
        "codigo_postal": u.codigo_postal,
        "municipio_alcaldia": u.municipio_alcaldia,
        "estado": u.estado,
        "salario_diario": u.salario_diario,
        "salario_diario_cotizacion": u.salario_diario_cotizacion,
        "fecha_ultimo_cambio_salario": u.fecha_ultimo_cambio_salario,
        "created_at": u.created_at,
        "updated_at": u.updated_at,
        "fingerprints_count": len(fids),
        "enrolled_fids": fids,
    }


@router.post("/sync-from-terminal/{device_id}", response_model=DeviceCommandResponse, status_code=status.HTTP_202_ACCEPTED)
async def sync_from_terminal(
    device_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: UserProfile = Depends(get_current_user),
):
    """Encola la orden DATA QUERY USERINFO para solicitar a la terminal la descarga de todo el personal y huellas."""
    stmt_device = select(Device).where(Device.id == device_id)
    res_device = await db.execute(stmt_device)
    device = res_device.scalar_one_or_none()
    if not device:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Terminal especificada no existe")

    cmd = DeviceCommand(
        id=uuid.uuid4(),
        device_id=device.id,
        cmd_text="DATA QUERY USERINFO",
        state=CommandState.PENDING,
    )
    db.add(cmd)
    await db.commit()
    await db.refresh(cmd)
    return cmd


@router.post("/{pin}/enroll-fingerprint", status_code=status.HTTP_202_ACCEPTED)
async def enroll_fingerprint(
    pin: str,
    payload: FingerprintEnrollRequest,
    db: AsyncSession = Depends(get_db),
    current_user: UserProfile = Depends(get_current_user),
):
    """
    Encola el enrolamiento de UN dedo en el reloj elegido. Si el trabajador no existe en ese reloj,
    se da de alta primero con sus datos. Devuelve el estado inicial para seguirlo en vivo.
    """
    from app.services.enrollment import active_enroll_on_device, enroll_status, ensure_user_on_device

    if not 0 <= payload.fid <= 9:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="El dedo (FID) debe estar entre 0 y 9.")
    device = await db.get(Device, payload.device_id)
    if device is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Reloj no encontrado.")
    busy = await active_enroll_on_device(db, device.id)
    if busy is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Ese reloj todavía está esperando otra captura de huella. Termínala o espera a que responda.",
        )

    user, created = await ensure_user_on_device(db, pin, device.id)
    if created:
        db.add(DeviceCommand(id=uuid.uuid4(), device_id=device.id, cmd_text=userinfo_command(user), state=CommandState.PENDING))
    cmd = DeviceCommand(
        id=uuid.uuid4(), device_id=device.id, state=CommandState.PENDING,
        cmd_text=f"ENROLL_FP PIN={pin}\tFID={payload.fid}\tRETRY={payload.retry}\tOVERWRITE={payload.overwrite}",
    )
    db.add(cmd)
    await db.commit()
    await db.refresh(cmd)
    status_ = await enroll_status(db, cmd)
    status_["alta_en_reloj"] = created
    return status_


@router.get("/enroll-commands/{command_id}")
async def get_enroll_status(
    command_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: UserProfile = Depends(get_current_user),
):
    """Estado en vivo de un enrolamiento: cola → reloj esperando → aceptada/rechazada → plantilla → verificada."""
    from app.services.enrollment import enroll_status

    cmd = await db.get(DeviceCommand, command_id)
    if cmd is None or not cmd.cmd_text.startswith("ENROLL_FP"):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Orden de enrolamiento no encontrada.")
    return await enroll_status(db, cmd)


@router.get("/{pin}/fingerprints")
async def fingerprints_by_device(
    pin: str,
    db: AsyncSession = Depends(get_db),
    current_user: UserProfile = Depends(get_current_user),
):
    """Dedos enrolados de la persona en CADA reloj (una persona puede estar en varios relojes)."""
    rows = (await db.execute(
        select(BiometricUser).options(selectinload(BiometricUser.fingerprints)).where(BiometricUser.pin == pin)
    )).scalars().all()
    return [
        {"device_id": u.device_id, "fids": sorted(f.fid for f in u.fingerprints),
         "plantillas": [{"fid": f.fid, "tamano_bytes": f.size, "actualizada_en": f.updated_at} for f in u.fingerprints]}
        for u in rows
    ]


@router.delete("/{pin}", status_code=status.HTTP_200_OK)
async def delete_user(
    pin: str,
    device_id: uuid.UUID = Query(...),
    db: AsyncSession = Depends(get_db),
    current_user: UserProfile = Depends(require_permission("employees", "delete")),
):
    """Marca usuario como inactivo y encola DATA DELETE USERINFO en el reloj."""
    stmt = select(BiometricUser).where(BiometricUser.device_id == device_id, BiometricUser.pin == pin)
    res = await db.execute(stmt)
    user = res.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Usuario no encontrado")

    user.is_active = False

    cmd = DeviceCommand(
        id=uuid.uuid4(),
        device_id=device_id,
        cmd_text=f"DATA DELETE USERINFO PIN={pin}",
        state=CommandState.PENDING,
    )
    db.add(cmd)

    # Eliminar también la fotografía de la memoria del reloj
    pic_cmd = DeviceCommand(
        id=uuid.uuid4(),
        device_id=device_id,
        cmd_text=f"DATA DELETE USERPIC PIN={pin}",
        state=CommandState.PENDING,
    )
    db.add(pic_cmd)

    await db.commit()
    return {"message": f"Usuario PIN {pin} desactivado y orden de eliminación de datos y foto encolada."}


def parse_flexible_date(val: Optional[str]) -> Optional[date]:
    if not val or not str(val).strip():
        return None
    s = str(val).strip()
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%Y/%m/%d"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            pass
    return None


@router.get("/import/template", status_code=status.HTTP_200_OK)
async def get_user_import_template(
    current_user: Optional[UserProfile] = Depends(get_optional_current_user),
):
    """
    Descarga una plantilla CSV para importación masiva de trabajadores con codificación UTF-8 BOM para Excel.
    """
    import csv
    import io

    headers = [
        "pin",
        "numero_trabajador",
        "nombres",
        "apellido_paterno",
        "apellido_materno",
        "fecha_alta",
        "turno",
        "salario_diario",
        "salario_diario_cotizacion",
        "rfc",
        "puesto",
        "curp",
        "nss_imss",
        "fecha_nacimiento",
        "card",
        "direccion_calle",
        "colonia",
        "codigo_postal",
        "municipio_alcaldia",
        "estado",
    ]
    sample_rows = [
        [
            "101",
            "EMP-101",
            "JUAN CARLOS",
            "PEREZ",
            "LOPEZ",
            "2022-03-15",
            "Turno General",
            "450.00",
            "472.50",
            "PELJ850315HA1",
            "Operador",
            "PELJ850315HDFRPA01",
            "12345678901",
            "1985-03-15",
            "",
            "Av. Hidalgo 123",
            "Centro",
            "06000",
            "Cuauhtémoc",
            "Ciudad de México",
        ],
        [
            "102",
            "EMP-102",
            "MARIA ELENA",
            "GARCIA",
            "HERNANDEZ",
            "2023-08-01",
            "Turno General",
            "520.00",
            "546.00",
            "GAHM900801HB2",
            "Supervisora de línea",
            "GAHM900801MDFRRN02",
            "98765432109",
            "1990-08-01",
            "",
            "Calle Juárez 45",
            "Reforma",
            "64000",
            "Monterrey",
            "Nuevo León",
        ],
    ]
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(headers)
    for row in sample_rows:
        writer.writerow(row)

    csv_data = output.getvalue()
    return Response(
        content=csv_data.encode("utf-8-sig"),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="plantilla_trabajadores.csv"'},
    )


@router.post("/import", response_model=UserImportResponse, status_code=status.HTTP_200_OK)
async def import_users(
    payload: UserImportRequest,
    db: AsyncSession = Depends(get_db),
    current_user: UserProfile = Depends(require_permission("employees", "create")),
):
    """
    Importa masivamente trabajadores desde un archivo o lista de registros,
    realizando altas, actualizaciones (upsert), asignación de turnos y sincronización con el reloj.
    """
    if not payload.users:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No se proporcionaron trabajadores para importar.")

    # Determinar terminal biométrica destino
    target_device_id = payload.default_device_id
    if not target_device_id:
        res_dev = await db.execute(select(Device).order_by(Device.created_at.asc()))
        first_dev = res_dev.scalars().first()
        if not first_dev:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No hay ninguna terminal biométrica registrada.")
        target_device_id = first_dev.id

    # Cargar catálogo de turnos para auto-asignación
    res_shifts = await db.execute(select(Shift).where(Shift.is_active == True))
    shifts = res_shifts.scalars().all()
    shifts_by_name = {s.nombre.strip().lower(): s for s in shifts}

    # Cargar usuarios existentes
    res_existing = await db.execute(select(BiometricUser))
    existing_users = {u.pin.strip(): u for u in res_existing.scalars().all()}

    creados = 0
    actualizados = 0
    errores = 0
    detalles: List[UserImportResultItem] = []

    for row in payload.users:
        pin = str(row.pin).strip()
        if not pin:
            errores += 1
            detalles.append(
                UserImportResultItem(
                    pin="DESCONOCIDO",
                    name=None,
                    action="error",
                    success=False,
                    message="El campo PIN es obligatorio.",
                )
            )
            continue

        # Formar nombre completo
        if row.nombres or row.apellido_paterno or row.apellido_materno:
            parts = [row.nombres, row.apellido_paterno, row.apellido_materno]
            full_name = " ".join(p.strip() for p in parts if p and p.strip()).upper()
        elif row.nombre_completo and row.nombre_completo.strip():
            full_name = row.nombre_completo.strip().upper()
        else:
            full_name = f"COLABORADOR {pin}"

        f_alta = parse_flexible_date(row.fecha_alta) or hoy_mx()
        f_nac = parse_flexible_date(row.fecha_nacimiento)

        # Buscar turno asociado si se especificó
        target_shift = None
        if row.turno and str(row.turno).strip():
            turno_key = str(row.turno).strip().lower()
            target_shift = shifts_by_name.get(turno_key)

        existing_user = existing_users.get(pin)

        if existing_user:
            if payload.mode == "create_only":
                detalles.append(
                    UserImportResultItem(
                        pin=pin,
                        name=existing_user.name,
                        action="omitido",
                        success=True,
                        message=f"El PIN {pin} ya existe; omitido en modo de solo creación.",
                    )
                )
                continue

            # Actualizar colaborador
            existing_user.name = full_name
            existing_user.nombre_reloj = full_name
            if row.numero_trabajador:
                existing_user.numero_trabajador = row.numero_trabajador.strip()
            if row.nombres:
                existing_user.nombres = row.nombres.strip()
            if row.apellido_paterno:
                existing_user.apellido_paterno = row.apellido_paterno.strip()
            if row.apellido_materno:
                existing_user.apellido_materno = row.apellido_materno.strip()
            if row.fecha_alta:
                existing_user.fecha_alta = f_alta
            if row.salario_diario is not None:
                existing_user.salario_diario = row.salario_diario
            if row.salario_diario_cotizacion is not None:
                existing_user.salario_diario_cotizacion = row.salario_diario_cotizacion
            if row.rfc:
                existing_user.rfc = row.rfc.strip().upper()
            if row.puesto:
                existing_user.puesto = row.puesto.strip()
            if row.curp:
                existing_user.curp = row.curp.strip().upper()
            if row.nss_imss:
                existing_user.nss_imss = row.nss_imss.strip()
            if f_nac:
                existing_user.fecha_nacimiento = f_nac
            if row.card:
                existing_user.card = row.card.strip()
            if row.direccion_calle:
                existing_user.direccion_calle = row.direccion_calle.strip()
            if row.colonia:
                existing_user.colonia = row.colonia.strip()
            if row.codigo_postal:
                existing_user.codigo_postal = row.codigo_postal.strip()
            if row.municipio_alcaldia:
                existing_user.municipio_alcaldia = row.municipio_alcaldia.strip()
            if row.estado:
                existing_user.estado = row.estado.strip()
            existing_user.is_active = True

            # Si se especificó turno, vincular UserShift
            if target_shift:
                # Verificar asignación activa
                stmt_us = select(UserShift).where(
                    UserShift.biometric_user_id == existing_user.id,
                    UserShift.shift_id == target_shift.id,
                    UserShift.end_date.is_(None),
                )
                res_us = await db.execute(stmt_us)
                if not res_us.scalar_one_or_none():
                    new_us = UserShift(
                        id=uuid.uuid4(),
                        biometric_user_id=existing_user.id,
                        shift_id=target_shift.id,
                        start_date=f_alta,
                        end_date=None,
                    )
                    db.add(new_us)

            # Encolar actualización biométrica al reloj
            cmd = DeviceCommand(
                id=uuid.uuid4(),
                device_id=existing_user.device_id,
                cmd_text=userinfo_command(existing_user),
                state=CommandState.PENDING,
            )
            db.add(cmd)

            actualizados += 1
            detalles.append(
                UserImportResultItem(
                    pin=pin,
                    name=full_name,
                    action="actualizado",
                    success=True,
                    message="Colaborador actualizado y sincronización al reloj encolada.",
                )
            )

        else:
            # Crear nuevo colaborador
            new_id = uuid.uuid4()
            row_device_id = row.device_id or target_device_id
            new_user = BiometricUser(
                id=new_id,
                device_id=row_device_id,
                pin=pin,
                name=full_name,
                nombre_reloj=full_name,
                priv=0,
                group_no=1,
                tz_mask="0001000000000000",
                is_active=True,
                numero_trabajador=row.numero_trabajador or pin,
                nombres=row.nombres.strip() if row.nombres else None,
                apellido_paterno=row.apellido_paterno.strip() if row.apellido_paterno else None,
                apellido_materno=row.apellido_materno.strip() if row.apellido_materno else None,
                curp=row.curp.strip().upper() if row.curp else None,
                rfc=row.rfc.strip().upper() if row.rfc else None,
                puesto=row.puesto.strip() if row.puesto else None,
                nss_imss=row.nss_imss.strip() if row.nss_imss else None,
                fecha_nacimiento=f_nac,
                fecha_alta=f_alta,
                card=row.card.strip() if row.card else None,
                direccion_calle=row.direccion_calle.strip() if row.direccion_calle else None,
                colonia=row.colonia.strip() if row.colonia else None,
                codigo_postal=row.codigo_postal.strip() if row.codigo_postal else None,
                municipio_alcaldia=row.municipio_alcaldia.strip() if row.municipio_alcaldia else None,
                estado=row.estado.strip() if row.estado else None,
                salario_diario=row.salario_diario,
                salario_diario_cotizacion=row.salario_diario_cotizacion,
            )
            db.add(new_user)
            existing_users[pin] = new_user

            # Asignar turno si se encontró
            if target_shift:
                new_us = UserShift(
                    id=uuid.uuid4(),
                    biometric_user_id=new_id,
                    shift_id=target_shift.id,
                    start_date=f_alta,
                    end_date=None,
                )
                db.add(new_us)

            # Encolar alta en el reloj
            cmd = DeviceCommand(
                id=uuid.uuid4(),
                device_id=row_device_id,
                cmd_text=userinfo_command(new_user),
                state=CommandState.PENDING,
            )
            db.add(cmd)

            creados += 1
            detalles.append(
                UserImportResultItem(
                    pin=pin,
                    name=full_name,
                    action="creado",
                    success=True,
                    message="Colaborador creado exitosamente y sincronización al reloj encolada.",
                )
            )

    await db.commit()

    return UserImportResponse(
        total_procesados=len(payload.users),
        creados=creados,
        actualizados=actualizados,
        errores=errores,
        detalles=detalles,
    )
