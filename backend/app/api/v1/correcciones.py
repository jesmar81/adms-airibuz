"""
Flujo semanal de pre-nómina (activación y plazos) y reclamaciones del trabajador.

- POST /correcciones: lo llama Frappe (portal del trabajador). Sin sesión: se autentica con HMAC
  (X-Frappe-Timestamp, X-Frappe-Signature) usando un secreto propio, distinto al de los webhooks.
- El resto lo usa RRHH desde ADMS.
"""
import json
import re
import uuid
from datetime import date, datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, ValidationError, field_validator
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, require_permission
from app.models.payroll_period import PayrollPeriod
from app.models.prenomina import CorrectionRequest
from app.models.user import BiometricUser
from app.schemas.auth import UserProfile
from app.services import corrections as svc
from app.services.app_settings import get_setting, set_setting
from app.services.payroll_workflow import FlujoError, get_flujo, set_flujo
from app.services.prenomina import sha256_hex
from app.services.webhooks import decrypt_secret, encrypt_secret
from app.workers import dispatch

router = APIRouter(tags=["Flujo de pre-nómina y reclamaciones"])

MAX_BODY = 64 * 1024
RE_HHMM = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")


def _is_admin(u: UserProfile) -> bool:
    return u.role in ("admin", "superadmin") or bool(getattr(u, "is_superadmin", False))


def _actor(u: UserProfile) -> str:
    return u.full_name or u.username


# ------------------------------------------------------------------ flujo
class FlujoIn(BaseModel):
    activo: Optional[bool] = None
    dias_reclamacion: Optional[int] = Field(None, ge=1, le=7)
    hora_cierre: Optional[str] = None


@router.get("/prenomina/flujo")
async def get_flow(db: AsyncSession = Depends(get_db), _: UserProfile = Depends(require_permission("payroll", "read"))):
    f = await get_flujo(db)
    f["tiene_secreto_correcciones"] = bool(await get_setting(db, svc.KEY_SECRET, None))
    return f


@router.put("/prenomina/flujo")
async def put_flow(payload: FlujoIn, db: AsyncSession = Depends(get_db),
                   current_user: UserProfile = Depends(require_permission("payroll", "update"))):
    if payload.activo is not None and not _is_admin(current_user):
        raise HTTPException(status_code=403, detail="Solo un administrador activa o desactiva el flujo.")
    try:
        f = await set_flujo(db, _actor(current_user), activo=payload.activo,
                            dias_reclamacion=payload.dias_reclamacion, hora_cierre=payload.hora_cierre)
    except FlujoError as e:
        raise HTTPException(status_code=e.status_code, detail=e.mensaje)
    f["tiene_secreto_correcciones"] = bool(await get_setting(db, svc.KEY_SECRET, None))
    return f


class SecretIn(BaseModel):
    secreto: str = Field(..., min_length=16, max_length=200)


@router.put("/prenomina/flujo/secreto-correcciones")
async def put_corrections_secret(payload: SecretIn, db: AsyncSession = Depends(get_db),
                                 current_user: UserProfile = Depends(require_permission("payroll", "update"))):
    """Secreto HMAC con el que Frappe firma las reclamaciones (el mismo va en ADMS Settings de Frappe)."""
    if not _is_admin(current_user):
        raise HTTPException(status_code=403, detail="Solo un administrador cambia el secreto.")
    await set_setting(db, svc.KEY_SECRET, encrypt_secret(payload.secreto), _actor(current_user))
    await db.commit()
    return {"ok": True}


# ------------------------------------------------------------------ desde Frappe
class FrappeCorrection(BaseModel):
    esquema: str
    solicitud_id: str = Field(..., min_length=8, max_length=80)
    pin: Optional[str] = Field(None, max_length=30)
    numero_trabajador: Optional[str] = Field(None, max_length=30)
    fecha: date
    tipo: str
    hora_propuesta: Optional[str] = None
    sentido_propuesto: Optional[str] = None
    motivo: str = Field(..., min_length=10, max_length=2000)
    solicitado_por: Optional[str] = Field(None, max_length=150)
    solicitado_en: Optional[datetime] = None
    referencia: dict

    @field_validator("hora_propuesta")
    @classmethod
    def _hhmm(cls, v):
        if v is not None and not RE_HHMM.match(v):
            raise ValueError("hora_propuesta debe ser HH:MM")
        return v


def _err(code: int, codigo: str, mensaje: str) -> JSONResponse:
    return JSONResponse(status_code=code, content={"ok": False, "error": codigo, "mensaje": mensaje})


@router.post("/correcciones", status_code=202)
async def receive_from_frappe(request: Request, db: AsyncSession = Depends(get_db)):
    """Reclamación enviada por Frappe (portal del trabajador). Respuesta 202 {"folio": …}."""
    enc = await get_setting(db, svc.KEY_SECRET, None)
    secret = decrypt_secret(enc) if enc else None
    if not secret:
        return _err(503, "no_configurado", "ADMS aún no tiene el secreto de reclamaciones.")
    body = await request.body()
    if len(body) > MAX_BODY:
        return _err(413, "muy_grande", "Cuerpo demasiado grande.")
    if not svc.verify_signature(secret, request.headers.get("X-Frappe-Timestamp", ""), body,
                                request.headers.get("X-Frappe-Signature", "")):
        return _err(401, "firma_invalida", "Firma o marca de tiempo inválida.")

    try:
        data = FrappeCorrection.model_validate(json.loads(body))
    except (ValueError, ValidationError) as e:
        return _err(422, "datos_invalidos", str(e)[:1000])
    if data.esquema != svc.SCHEMA:
        return _err(422, "esquema", f"Esquema esperado: {svc.SCHEMA}")
    idem = request.headers.get("Idempotency-Key")
    if idem and idem != data.solicitud_id:
        return _err(422, "idempotency", "Idempotency-Key debe ser igual a solicitud_id.")

    body_hash = sha256_hex(body.decode("utf-8"))
    prev = (await db.execute(select(CorrectionRequest).where(
        CorrectionRequest.solicitud_id == data.solicitud_id))).scalar_one_or_none()
    if prev:
        if prev.body_sha256 != body_hash:
            return _err(409, "solicitud_distinta", "Ya existe una solicitud con ese id y otro contenido.")
        return JSONResponse(status_code=202, content={"ok": True, "duplicado": True, "folio": prev.folio,
                                                       "estatus": prev.estatus})

    conds = []
    if data.pin:
        conds.append(BiometricUser.pin == data.pin)
    if data.numero_trabajador:
        conds.append(BiometricUser.numero_trabajador == data.numero_trabajador)
    worker = (await db.execute(select(BiometricUser).where(or_(*conds)).order_by(BiometricUser.is_active.desc()))
              ).scalars().first() if conds else None
    if worker is None:
        return _err(404, "trabajador_no_encontrado", "No existe un trabajador con ese PIN o número.")

    period = await svc.period_for_date(db, data.fecha)
    if period is None:
        return _err(409, "semana_no_publicada", "No hay semana de pre-nómina para esa fecha.")
    ref_hash = (data.referencia or {}).get("documento_sha256")
    if ref_hash not in await svc.snapshot_hashes(db, period.id):
        return _err(422, "documento_no_coincide",
                    "El documento_sha256 de la referencia no corresponde a ninguna versión de esa semana.")
    try:
        corr = await svc.create(
            db, period, origen="frappe", pin=worker.pin, fecha=data.fecha, tipo=data.tipo, motivo=data.motivo,
            hora_propuesta=data.hora_propuesta, sentido_propuesto=data.sentido_propuesto,
            solicitado_por=data.solicitado_por, solicitado_en=data.solicitado_en, referencia=data.referencia,
            solicitud_id=data.solicitud_id, body_sha256=body_hash,
        )
    except svc.CorrectionError as e:
        await db.rollback()
        return _err(e.status_code, e.codigo, e.mensaje)
    await db.commit()
    return {"ok": True, "folio": corr.folio, "estatus": corr.estatus,
            "reclamaciones_hasta": period.reclamaciones_hasta}


# ------------------------------------------------------------------ RRHH
async def _names(db: AsyncSession, pins) -> dict:
    rows = (await db.execute(select(BiometricUser).where(BiometricUser.pin.in_(list(pins) or [""])))).scalars().all()
    return {u.pin: u.nombre_completo for u in rows}


@router.get("/payroll-periods/{period_id}/correcciones")
async def list_corrections(period_id: uuid.UUID, db: AsyncSession = Depends(get_db),
                           _: UserProfile = Depends(require_permission("payroll", "read"))):
    rows = (await db.execute(select(CorrectionRequest).where(CorrectionRequest.period_id == period_id)
                             .order_by(CorrectionRequest.created_at))).scalars().all()
    names = await _names(db, {r.pin for r in rows})
    return [svc.out(r, names.get(r.pin)) for r in rows]


class PresencialIn(BaseModel):
    pin: str = Field(..., max_length=30)
    fecha: Optional[date] = None
    tipo: str = "otro"
    motivo: str = Field(..., min_length=5, max_length=2000)
    hora_propuesta: Optional[str] = None
    sentido_propuesto: Optional[str] = None

    @field_validator("hora_propuesta")
    @classmethod
    def _hhmm(cls, v):
        if v and not RE_HHMM.match(v):
            raise ValueError("hora_propuesta debe ser HH:MM")
        return v or None


@router.post("/payroll-periods/{period_id}/correcciones", status_code=201)
async def create_presencial(period_id: uuid.UUID, payload: PresencialIn, db: AsyncSession = Depends(get_db),
                            current_user: UserProfile = Depends(require_permission("payroll", "update"))):
    """Reclamación hecha en persona ante RRHH."""
    period = await db.get(PayrollPeriod, period_id)
    if not period:
        raise HTTPException(status_code=404, detail="Periodo no encontrado.")
    worker = (await db.execute(select(BiometricUser).where(BiometricUser.pin == payload.pin))).scalars().first()
    if not worker:
        raise HTTPException(status_code=404, detail="No existe un trabajador con ese PIN.")
    try:
        corr = await svc.create(
            db, period, origen="presencial", pin=payload.pin, fecha=payload.fecha, tipo=payload.tipo,
            motivo=payload.motivo, hora_propuesta=payload.hora_propuesta,
            sentido_propuesto=payload.sentido_propuesto, solicitado_por=worker.nombre_completo,
            capturado_por=_actor(current_user),
        )
    except svc.CorrectionError as e:
        raise HTTPException(status_code=e.status_code, detail=e.mensaje)
    await db.commit()
    return svc.out(corr, worker.nombre_completo)


class ResolveIn(BaseModel):
    estatus: str
    comentario: str = Field(..., min_length=5, max_length=2000)


@router.put("/correcciones/{correction_id}/resolver")
async def resolve_correction(correction_id: uuid.UUID, payload: ResolveIn, db: AsyncSession = Depends(get_db),
                             current_user: UserProfile = Depends(require_permission("payroll", "update"))):
    corr = await db.get(CorrectionRequest, correction_id)
    if not corr:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Reclamación no encontrada.")
    try:
        deliveries = await svc.resolve(db, corr, payload.estatus, payload.comentario, _actor(current_user))
    except svc.CorrectionError as e:
        raise HTTPException(status_code=e.status_code, detail=e.mensaje)
    await db.commit()
    for d in deliveries:
        dispatch.enqueue("deliver_webhook_task", str(d.id))
    return svc.out(corr)
