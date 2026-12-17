"""
Reclamaciones del trabajador sobre su semana publicada.

Llegan por tres caminos y todas se resuelven igual en ADMS:
  - frappe:     desde el portal del trabajador, firmadas con HMAC (POST /api/v1/correcciones).
  - presencial: RRHH la captura cuando el trabajador la hace en persona.
  - acuse:      el trabajador firma el acuse "con observaciones" (se crea sola).

Solo se aceptan mientras la semana está publicada y dentro del plazo. Una reclamación pendiente
impide el cierre. Resolverla (aprobada o rechazada, con comentario) la vuelve inmutable; si vino de
Frappe se le devuelve `correccion.resuelta`. Aprobarla NO cambia checadas por sí sola: el cambio de
tiempo se hace con un ajuste (que pasa por su propia aprobación) y entra en la versión final al cerrar.
"""
from __future__ import annotations

import hashlib
import hmac
import time as _time
import uuid
from datetime import date, datetime, timezone
from typing import Optional

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.hoy import MX
from app.models.payroll_period import PayrollPeriod
from app.models.prenomina import CorrectionRequest, PayrollPeriodSnapshot
from app.services.prenomina import EVENT_CORRECCION, canonical_json, sha256_hex

SCHEMA = "adms.correccion.v1"
TIPOS = ("checada_faltante", "checada_incorrecta", "incidencia", "otro")
SENTIDOS = ("entrada", "salida", "salida_comida", "regreso_comida", "salida_descanso", "regreso_descanso")
KEY_SECRET = "correcciones_secret"
MAX_SKEW_S = 300


class CorrectionError(Exception):
    def __init__(self, mensaje: str, status_code: int = 409, codigo: str = "no_permitido"):
        super().__init__(mensaje)
        self.mensaje = mensaje
        self.status_code = status_code
        self.codigo = codigo


def verify_signature(secret: str, timestamp: str, body: bytes, signature: str, now: Optional[float] = None) -> bool:
    try:
        ts = int(timestamp)
    except (TypeError, ValueError):
        return False
    if abs((now if now is not None else _time.time()) - ts) > MAX_SKEW_S:
        return False
    expected = "sha256=" + hmac.new(secret.encode(), timestamp.encode() + b"." + body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature or "")


async def period_for_date(db: AsyncSession, fecha: date) -> Optional[PayrollPeriod]:
    return (await db.execute(select(PayrollPeriod).where(
        PayrollPeriod.fecha_inicio <= fecha, PayrollPeriod.fecha_fin >= fecha)
        .order_by(PayrollPeriod.created_at.desc()))).scalars().first()


def check_open(period: PayrollPeriod) -> None:
    if period.status != "publicado":
        raise CorrectionError(
            "La semana no está publicada para revisión." if period.status == "abierto"
            else "La semana ya se cerró; la reclamación debe tratarse con RRHH como ajuste en la siguiente nómina.",
            409, "semana_no_publicada" if period.status == "abierto" else "semana_cerrada")
    if period.reclamaciones_hasta and datetime.now(timezone.utc) >= period.reclamaciones_hasta:
        raise CorrectionError(
            "El plazo para reclamar terminó el "
            f"{period.reclamaciones_hasta.astimezone(MX).strftime('%d/%m/%Y %H:%M')}.", 409, "plazo_vencido")


async def _folio(db: AsyncSession, period: PayrollPeriod) -> str:
    n = (await db.execute(select(func.count()).select_from(CorrectionRequest).where(
        CorrectionRequest.period_id == period.id))).scalar_one()
    return f"REC-{period.fecha_inicio:%Y%m%d}-{n + 1:03d}"


async def create(db: AsyncSession, period: PayrollPeriod, *, origen: str, pin: str, motivo: str,
                 fecha: Optional[date] = None, tipo: str = "otro", hora_propuesta: Optional[str] = None,
                 sentido_propuesto: Optional[str] = None, solicitado_por: Optional[str] = None,
                 solicitado_en: Optional[datetime] = None, referencia: Optional[dict] = None,
                 solicitud_id: Optional[str] = None, body_sha256: Optional[str] = None,
                 capturado_por: Optional[str] = None) -> CorrectionRequest:
    check_open(period)
    if fecha is not None and not (period.fecha_inicio <= fecha <= period.fecha_fin):
        raise CorrectionError("La fecha no pertenece a la semana publicada.", 422, "fecha_fuera_de_semana")
    if tipo not in TIPOS:
        raise CorrectionError(f"Tipo inválido. Use: {', '.join(TIPOS)}", 422, "tipo_invalido")
    if sentido_propuesto and sentido_propuesto not in SENTIDOS:
        raise CorrectionError(f"Sentido inválido. Use: {', '.join(SENTIDOS)}", 422, "sentido_invalido")
    corr = CorrectionRequest(
        id=uuid.uuid4(), folio=await _folio(db, period), solicitud_id=solicitud_id, origen=origen,
        period_id=period.id, version=period.version, pin=pin, fecha=fecha, tipo=tipo,
        hora_propuesta=hora_propuesta, sentido_propuesto=sentido_propuesto, motivo=motivo.strip(),
        solicitado_por=solicitado_por, solicitado_en=solicitado_en or datetime.now(timezone.utc),
        referencia=referencia, body_sha256=body_sha256, estatus="pendiente", capturado_por=capturado_por,
    )
    db.add(corr)
    await db.flush()
    return corr


async def snapshot_hashes(db: AsyncSession, period_id) -> set:
    return set((await db.execute(select(PayrollPeriodSnapshot.payload_hash).where(
        PayrollPeriodSnapshot.period_id == period_id))).scalars().all())


def resolution_document(corr: CorrectionRequest) -> dict:
    return {
        "esquema": SCHEMA,
        "evento": EVENT_CORRECCION,
        "solicitud_id": corr.solicitud_id,
        "folio": corr.folio,
        "pin": corr.pin,
        "fecha": corr.fecha.isoformat() if corr.fecha else None,
        "estatus": corr.estatus,
        "resuelto_por": corr.resuelto_por,
        "resuelto_en": corr.resuelto_en.astimezone(MX).replace(microsecond=0).isoformat() if corr.resuelto_en else None,
        "comentario": corr.comentario,
        "periodo_id": str(corr.period_id),
        "version_reclamada": corr.version,
        # La semana corregida llega como versión final (prenomina.tiempos / prenomina.incidencias) al cerrar.
        "nueva_version": None,
    }


async def resolve(db: AsyncSession, corr: CorrectionRequest, estatus: str, comentario: str, actor: str) -> list:
    from app.services.webhooks import create_correction_deliveries

    if corr.estatus != "pendiente":
        raise CorrectionError(f"La reclamación {corr.folio} ya fue resuelta.")
    if estatus not in ("aprobada", "rechazada"):
        raise CorrectionError("Use 'aprobada' o 'rechazada'.", 422)
    period = await db.get(PayrollPeriod, corr.period_id)
    if period.status in ("cerrado", "enviado"):
        raise CorrectionError("La semana ya se cerró.")
    corr.estatus = estatus
    corr.comentario = comentario.strip()
    corr.resuelto_por = actor
    corr.resuelto_en = datetime.now(timezone.utc)
    doc = resolution_document(corr)
    corr.resolucion_sha256 = sha256_hex(canonical_json(doc))
    corr.resolucion = canonical_json({**doc, "resolucion_sha256": corr.resolucion_sha256})
    await db.flush()
    deliveries = await create_correction_deliveries(db, corr)
    # Si ya no quedan reclamaciones, el cierre automático puede reintentar sin el aviso viejo.
    if period.cierre_bloqueo and "reclamaci" in period.cierre_bloqueo:
        period.cierre_bloqueo = None
    return deliveries


def out(c: CorrectionRequest, nombre: Optional[str] = None) -> dict:
    return {
        "id": str(c.id), "folio": c.folio, "origen": c.origen, "solicitud_id": c.solicitud_id,
        "pin": c.pin, "nombre": nombre, "fecha": c.fecha, "tipo": c.tipo, "hora_propuesta": c.hora_propuesta,
        "sentido_propuesto": c.sentido_propuesto, "motivo": c.motivo, "solicitado_por": c.solicitado_por,
        "solicitado_en": c.solicitado_en, "version": c.version, "referencia": c.referencia,
        "estatus": c.estatus, "resuelto_por": c.resuelto_por, "resuelto_en": c.resuelto_en,
        "comentario": c.comentario, "resolucion_sha256": c.resolucion_sha256, "capturado_por": c.capturado_por,
    }
