"""
Alta, actualización y baja de trabajadores enviados por Frappe (RRHH).

- La llave es el Employee de Frappe (`empleado_id`), guardado en `biometric_users.frappe_employee_id`.
- La primera vez que llega un trabajador que ya existe en ADMS se liga por su PIN (si la CURP coincide),
  así los trabajadores ya capturados no se duplican.
- Si Frappe no manda PIN, ADMS asigna el siguiente libre y lo devuelve para que Frappe lo guarde.
- Un trabajador tiene un renglón por reloj; todos se actualizan juntos y cada reloj recibe su orden.
- La baja solo desactiva y quita al trabajador de los relojes: nunca se borra su histórico.
- No se reciben salario, banco ni CLABE: el reloj no los necesita.
"""
from __future__ import annotations

import uuid
from datetime import date
from typing import List, Literal, Optional

from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.command import CommandState, DeviceCommand
from app.models.device import Device
from app.models.fingerprint import Fingerprint
from app.models.user import BiometricUser
from app.services import worker_import as wi
from app.services.enrollment import userinfo_command

SCHEMA_ONE = "frappe.empleado.v1"
SCHEMA_BULK = "frappe.empleados.v1"
KEY_SECRET = "empleados_secret"
MAX_BULK = 500

# Campos de texto que se copian tal cual (vacío = no se toca lo que ya tiene ADMS).
_TEXTO = ("numero_trabajador", "nombres", "apellido_paterno", "apellido_materno", "rfc", "curp", "nss_imss", "puesto")


class EmpleadoFrappe(BaseModel):
    evento: Literal["empleado.upsert", "empleado.baja"] = "empleado.upsert"
    empleado_id: str = Field(..., min_length=1, max_length=140)
    pin: Optional[str] = Field(None, max_length=9)
    numero_trabajador: Optional[str] = Field(None, max_length=50)
    nombres: Optional[str] = Field(None, max_length=100)
    apellido_paterno: Optional[str] = Field(None, max_length=100)
    apellido_materno: Optional[str] = Field(None, max_length=100)
    nombre_completo: Optional[str] = Field(None, max_length=200)
    rfc: Optional[str] = Field(None, max_length=13)
    curp: Optional[str] = Field(None, max_length=18)
    nss: Optional[str] = Field(None, max_length=11)
    fecha_ingreso: Optional[date] = None
    estatus: Literal["activo", "baja"] = "activo"
    fecha_baja: Optional[date] = None
    departamento: Optional[str] = Field(None, max_length=140)  # se acepta pero ADMS no lo guarda
    puesto: Optional[str] = Field(None, max_length=100)
    actualizado_en: Optional[str] = Field(None, max_length=40)


class Rechazo(Exception):
    def __init__(self, status: int, codigo: str, mensaje: str, errores: Optional[List[str]] = None):
        super().__init__(mensaje)
        self.status, self.codigo, self.mensaje, self.errores = status, codigo, mensaje, errores or []


def _txt(v) -> Optional[str]:
    return str(v).strip() if v is not None and str(v).strip() else None


def _cmd(db: AsyncSession, device_id: uuid.UUID, text: str) -> None:
    db.add(DeviceCommand(id=uuid.uuid4(), device_id=device_id, cmd_text=text, state=CommandState.PENDING))


async def _siguiente_pin(db: AsyncSession) -> str:
    pins = (await db.execute(select(BiometricUser.pin))).scalars().all()
    nums = [int(p) for p in pins if p and p.isdigit()]
    return str(max(nums, default=0) + 1)


async def _reloj_para_altas(db: AsyncSession) -> uuid.UUID:
    dev = (await db.execute(
        select(Device.id).where(Device.authorization_status == "authorized")
        .order_by(Device.last_seen.desc().nullslast()).limit(1)
    )).scalar_one_or_none()
    if dev is None:
        raise Rechazo(409, "sin_reloj", "No hay ningún reloj autorizado para dar de alta al trabajador.")
    return dev


def _resultado(accion: str, e: EmpleadoFrappe, rows: List[BiometricUser], avisos: List[str]) -> dict:
    return {"ok": True, "accion": accion, "empleado_id": e.empleado_id, "pin": rows[0].pin,
            "adms_id": str(rows[0].id), "activo": rows[0].is_active, "avisos": avisos}


async def _baja(db: AsyncSession, e: EmpleadoFrappe, rows: List[BiometricUser], hoy: date) -> dict:
    if not rows:
        raise Rechazo(404, "no_encontrado", "Ese trabajador no existe en ADMS.")
    if not any(r.is_active for r in rows):
        return _resultado("sin_cambios", e, rows, ["Ya estaba dado de baja."])
    for r in rows:
        if r.is_active:
            _cmd(db, r.device_id, f"DATA DELETE USERINFO PIN={r.pin}")
            _cmd(db, r.device_id, f"DATA DELETE USERPIC PIN={r.pin}")
        r.is_active = False
    # La huella se borra al terminar la relación (aviso de privacidad); las checadas se conservan.
    await db.execute(delete(Fingerprint).where(Fingerprint.biometric_user_id.in_([r.id for r in rows])))
    for r in rows:
        r.fecha_baja = e.fecha_baja or r.fecha_baja or hoy
        r.frappe_employee_id = e.empleado_id
    return _resultado("baja", e, rows, ["Se quitó de los relojes; su histórico se conserva."])


async def procesar(db: AsyncSession, e: EmpleadoFrappe, hoy: date) -> dict:
    """Aplica un trabajador. Lanza Rechazo si no se puede; no hace commit."""
    pin = _txt(e.pin)
    if pin and not wi.RE_PIN.match(pin):
        raise Rechazo(422, "datos_invalidos", f"PIN «{pin}» no válido: solo dígitos, hasta 9.")

    rows = (await db.execute(select(BiometricUser).where(BiometricUser.frappe_employee_id == e.empleado_id)
                             .order_by(BiometricUser.created_at))).scalars().all()
    if rows:
        if pin and pin != rows[0].pin:
            raise Rechazo(409, "cambio_de_pin",
                          f"En ADMS este trabajador tiene el PIN {rows[0].pin}; cambiar el PIN se hace en ADMS, no por sincronización.")
        pin = rows[0].pin
    elif pin:
        rows = (await db.execute(select(BiometricUser).where(BiometricUser.pin == pin)
                                 .order_by(BiometricUser.created_at))).scalars().all()
        otro = next((r.frappe_employee_id for r in rows if r.frappe_employee_id), None)
        if otro and otro != e.empleado_id:
            raise Rechazo(409, "pin_en_uso", f"El PIN {pin} ya está ligado al empleado {otro} de Frappe.")
        curp_adms = next((r.curp.upper() for r in rows if r.curp), None)
        curp_frappe = (_txt(e.curp) or "").upper() or None
        if curp_adms and curp_frappe and curp_adms != curp_frappe:
            raise Rechazo(409, "curp_no_coincide",
                          f"El PIN {pin} en ADMS es de otra persona (su CURP no coincide). Revisa el PIN en Frappe.")

    if e.evento == "empleado.baja":
        return await _baja(db, e, list(rows), hoy)

    nuevo_pin = None
    if not rows and not pin:
        pin = nuevo_pin = await _siguiente_pin(db)

    row = {
        "fila": 1, "pin": pin, "numero_trabajador": _txt(e.numero_trabajador), "nombres": _txt(e.nombres),
        "apellido_paterno": _txt(e.apellido_paterno), "apellido_materno": _txt(e.apellido_materno),
        "nombre_completo": _txt(e.nombre_completo),
        "fecha_alta": e.fecha_ingreso.isoformat() if e.fecha_ingreso else None,
        "curp": _txt(e.curp), "rfc": _txt(e.rfc), "nss_imss": _txt(e.nss), "puesto": _txt(e.puesto),
    }
    _, turnos, existentes = await wi.import_context(db, hoy)
    rev = wi.validate_rows([row], existentes, turnos, hoy, "upsert")[0]
    if rev.errores:
        raise Rechazo(422, "datos_invalidos", "; ".join(rev.errores), rev.errores)
    avisos = [a for a in rev.avisos if "dado de baja" not in a]
    nombre = wi.full_name_of(row)
    alta = wi.parse_date(row["fecha_alta"])

    if not rows:
        device_id = await _reloj_para_altas(db)
        u = BiometricUser(
            id=uuid.uuid4(), device_id=device_id, pin=pin, name=nombre, nombre_reloj=nombre,
            priv=0, group_no=1, tz_mask="0001000000000000", is_active=e.estatus == "activo",
            frappe_employee_id=e.empleado_id, numero_trabajador=row["numero_trabajador"] or pin,
            fecha_alta=alta or hoy, fecha_baja=e.fecha_baja if e.estatus == "baja" else None,
            **{k: (row[k].upper() if k in ("rfc", "curp") else row[k]) for k in _TEXTO if k != "numero_trabajador" and row[k]},
        )
        db.add(u)
        await db.flush()
        if u.is_active:
            _cmd(db, device_id, userinfo_command(u))
        avisos.append("Asigna su turno en ADMS (Trabajadores) para que se calculen sus tiempos.")
        if nuevo_pin:
            avisos.append(f"ADMS le asignó el PIN {nuevo_pin}; guárdalo en Frappe (adms_pin).")
        return _resultado("creado", e, [u], avisos)

    cambio = False
    for r in rows:
        antes_nombre, antes_activo = r.nombre_reloj or r.name, r.is_active
        valores = {k: (row[k].upper() if k in ("rfc", "curp") else row[k]) for k in _TEXTO if row[k]}
        if nombre:
            valores.update(name=nombre, nombre_reloj=nombre)
        if alta:
            valores["fecha_alta"] = alta
        valores["frappe_employee_id"] = e.empleado_id
        if e.estatus == "activo" and not r.is_active:
            valores.update(is_active=True, fecha_baja=None)
        for k, v in valores.items():
            if getattr(r, k) != v:
                setattr(r, k, v)
                cambio = True
        if r.is_active and ((r.nombre_reloj or r.name) != antes_nombre or not antes_activo):
            _cmd(db, r.device_id, userinfo_command(r))
        if not antes_activo and r.is_active:
            avisos.append("Se reactivó: vuelve a enrolar sus huellas si ya no están en el reloj.")

    if e.estatus == "baja" and any(r.is_active for r in rows):
        res = await _baja(db, e, list(rows), hoy)
        res["avisos"] = avisos + res["avisos"]
        return res
    return _resultado("actualizado" if cambio else "sin_cambios", e, list(rows), list(dict.fromkeys(avisos)))
