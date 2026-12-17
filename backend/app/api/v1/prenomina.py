"""
Pre-nómina semanal: validación previa al cierre, versiones congeladas, entrega por webhook al
sistema de nómina (Frappe), catálogo de conceptos y acuses impresos del trabajador.
"""
import json
import re
import uuid
from datetime import date, datetime, timezone
from typing import Dict, List, Optional

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from pydantic import BaseModel, Field, HttpUrl, field_validator
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, require_permission
from app.core.hoy import hoy_mx
from app.models.payroll_period import PayrollPeriod
from app.models.prenomina import (
    PayrollAcknowledgment,
    PayrollConcept,
    PayrollPeriodSnapshot,
    WebhookDelivery,
    WebhookEndpoint,
)
from app.models.summary import AttendanceSummary
from app.models.user import BiometricUser
from app.schemas.auth import UserProfile
from app.services.acknowledgments import ACK_STATUSES, acks_for, build_acuses_pdf
from app.services.app_settings import get_setting, set_setting
from app.services.prenomina import (ALL_EVENTS, DATA_EVENTS, PERIOD_EVENTS,
                                    blocking_issues, canonical_json, event_bodies, period_warnings)
from app.services.webhooks import create_deliveries, encrypt_secret, sign
from app.workers import dispatch

router = APIRouter(tags=["Pre-nómina e integración con nómina"])


async def _period(db: AsyncSession, period_id: uuid.UUID) -> PayrollPeriod:
    p = await db.get(PayrollPeriod, period_id)
    if not p:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Periodo no encontrado.")
    return p


async def _ack_version(db: AsyncSession, period: PayrollPeriod) -> Optional[int]:
    """Versión con acuses: la publicada (la final, al cerrar, no genera acuses nuevos)."""
    from sqlalchemy import func
    return (await db.execute(select(func.max(PayrollAcknowledgment.version)).where(
        PayrollAcknowledgment.period_id == period.id))).scalar_one()


async def _snapshot(db: AsyncSession, period: PayrollPeriod, version: Optional[int]) -> PayrollPeriodSnapshot:
    v = version or period.version
    if not v:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="El periodo aún no tiene versiones cerradas.")
    snap = (await db.execute(select(PayrollPeriodSnapshot).where(
        PayrollPeriodSnapshot.period_id == period.id, PayrollPeriodSnapshot.version == v))).scalar_one_or_none()
    if not snap:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"No existe la versión {v}.")
    return snap


# ------------------------------------------------------------------ validación y versiones
@router.get("/payroll-periods/{period_id}/validacion")
async def period_validation(
    period_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _: UserProfile = Depends(require_permission("payroll", "read")),
):
    """Pendientes que impiden cerrar y alertas legales de la semana (con los resúmenes actuales)."""
    period = await _period(db, period_id)
    issues = await blocking_issues(db, period)
    rows = (await db.execute(select(AttendanceSummary.employee_pin, AttendanceSummary.fecha, AttendanceSummary.alertas_legales).where(
        AttendanceSummary.fecha >= period.fecha_inicio, AttendanceSummary.fecha <= period.fecha_fin))).all()
    alertas = [{"pin": p, "fecha": f.isoformat(), "alerta": a} for p, f, al in rows for a in (al or [])]
    from app.services.payroll_workflow import get_flujo, reclamaciones_pendientes
    flujo = await get_flujo(db)
    ahora = datetime.now(timezone.utc)
    reclamaciones = await reclamaciones_pendientes(db, period.id)
    puede_publicar = (flujo["activo"] and not issues and period.status == "abierto"
                      and period.fecha_inicio >= date.fromisoformat(flujo["registro_inicio"]) and hoy_mx() > period.fecha_fin)
    puede_cerrar = (flujo["activo"] and not issues and not reclamaciones and period.status == "publicado"
                    and (period.reclamaciones_hasta is None or ahora >= period.reclamaciones_hasta))
    return {"puede_publicar": puede_publicar, "puede_cerrar": puede_cerrar, "estatus": period.status,
            "flujo_activo": flujo["activo"], "registro_inicio": flujo["registro_inicio"],
            "reclamaciones_pendientes": reclamaciones, "pendientes": issues, "avisos": await period_warnings(db, period), "alertas_legales": alertas}


@router.get("/payroll-periods/{period_id}/versiones")
async def list_versions(
    period_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _: UserProfile = Depends(require_permission("payroll", "read")),
):
    await _period(db, period_id)
    rows = (await db.execute(select(PayrollPeriodSnapshot).where(PayrollPeriodSnapshot.period_id == period_id)
                             .order_by(PayrollPeriodSnapshot.version))).scalars().all()
    return [{"version": r.version, "sha256": r.payload_hash, "empleados": r.empleados,
             "creado_por": r.created_by, "creado_en": r.created_at} for r in rows]


@router.get("/payroll-periods/{period_id}/versiones/{version}")
async def get_version(
    period_id: uuid.UUID,
    version: int,
    db: AsyncSession = Depends(get_db),
    _: UserProfile = Depends(require_permission("payroll", "read")),
):
    snap = await _snapshot(db, await _period(db, period_id), version)
    return {"version": snap.version, "sha256": snap.payload_hash, "documento": json.loads(snap.payload)}


@router.get("/payroll-periods/{period_id}/prenomina")
async def get_event_body(
    period_id: uuid.UUID,
    evento: str = Query(..., description="prenomina.tiempos | prenomina.incidencias"),
    version: Optional[int] = None,
    db: AsyncSession = Depends(get_db),
    _: UserProfile = Depends(require_permission("payroll", "export")),
):
    """Mismo JSON que se envía por webhook (útil para que el sistema de nómina lo consulte por API)."""
    if evento not in PERIOD_EVENTS:
        raise HTTPException(status_code=400, detail=f"Evento inválido. Use uno de: {', '.join(PERIOD_EVENTS)}")
    snap = await _snapshot(db, await _period(db, period_id), version)
    prev = snap.version - 1 if snap.version > 1 else None
    body = canonical_json(event_bodies(json.loads(snap.payload), snap.payload_hash, prev)[evento])
    return Response(content=body, media_type="application/json; charset=utf-8")


# ------------------------------------------------------------------ entregas
@router.get("/payroll-periods/{period_id}/entregas")
async def list_deliveries(
    period_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _: UserProfile = Depends(require_permission("payroll", "read")),
):
    rows = (await db.execute(
        select(WebhookDelivery, WebhookEndpoint.nombre)
        .join(WebhookEndpoint, WebhookEndpoint.id == WebhookDelivery.endpoint_id)
        .where(WebhookDelivery.period_id == period_id).order_by(WebhookDelivery.version.desc(), WebhookDelivery.evento)
    )).all()
    return [{
        "id": str(d.id), "destino": n, "version": d.version, "evento": d.evento, "estatus": d.status,
        "intentos": d.attempts, "respuesta_http": d.response_status, "error": d.last_error,
        "siguiente_intento": d.next_attempt_at, "entregado_en": d.delivered_at, "sha256_cuerpo": d.body_hash,
    } for d, n in rows]


@router.post("/payroll-periods/{period_id}/enviar")
async def send_period(
    period_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _: UserProfile = Depends(require_permission("payroll", "update")),
):
    """(Re)envía la versión vigente: crea entregas para destinos nuevos y reencola las fallidas."""
    period = await _period(db, period_id)
    if period.status == "abierto":
        raise HTTPException(status_code=409, detail="Solo se envían semanas publicadas o cerradas.")
    snap = await _snapshot(db, period, None)
    created = await create_deliveries(db, period, snap, DATA_EVENTS)
    if period.status in ("cerrado", "enviado") and period.cerrado_at:
        from app.services.webhooks import create_cierre_deliveries
        created += await create_cierre_deliveries(db, period, snap, period.cerrado_at)
    failed = (await db.execute(select(WebhookDelivery).where(
        WebhookDelivery.period_id == period.id, WebhookDelivery.version == snap.version,
        WebhookDelivery.status.in_(("error", "reintentando", "pendiente"))))).scalars().all()
    for d in failed:
        d.status = "pendiente"
        d.next_attempt_at = datetime.now(timezone.utc)
    await db.commit()
    ids = {str(d.id) for d in created} | {str(d.id) for d in failed}
    for i in ids:
        dispatch.enqueue("deliver_webhook_task", i)
    return {"encoladas": len(ids)}


# ------------------------------------------------------------------ acuses
class AckIn(BaseModel):
    status: str
    observaciones: Optional[str] = Field(None, max_length=2000)

    @field_validator("status")
    @classmethod
    def _valid(cls, v):
        if v not in ACK_STATUSES:
            raise ValueError(f"Estatus inválido. Use: {', '.join(ACK_STATUSES)}")
        return v


@router.get("/payroll-periods/{period_id}/acuses")
async def list_acks(
    period_id: uuid.UUID,
    version: Optional[int] = None,
    db: AsyncSession = Depends(get_db),
    _: UserProfile = Depends(require_permission("payroll", "read")),
):
    period = await _period(db, period_id)
    snap = await _snapshot(db, period, version or await _ack_version(db, period))
    payload = json.loads(snap.payload)
    names = {e["pin"]: e.get("nombre") for e in payload["empleados"]}
    acks = await acks_for(db, period.id, snap.version)
    items = [{
        "pin": pin, "nombre": names.get(pin), "folio": a.folio, "estatus": a.status, "observaciones": a.observaciones,
        "capturado_por": a.capturado_por, "capturado_en": a.capturado_at, "huella": a.documento_hash,
    } for pin, a in sorted(acks.items())]
    resumen: Dict[str, int] = {s: 0 for s in ACK_STATUSES}
    for i in items:
        resumen[i["estatus"]] += 1
    return {"version": snap.version, "vigente": snap.version == await _ack_version(db, period), "resumen": resumen, "acuses": items}


@router.get("/payroll-periods/{period_id}/acuses.pdf")
async def acks_pdf(
    period_id: uuid.UUID,
    pin: Optional[List[str]] = Query(None),
    version: Optional[int] = None,
    db: AsyncSession = Depends(get_db),
    _: UserProfile = Depends(require_permission("payroll", "export")),
):
    period = await _period(db, period_id)
    snap = await _snapshot(db, period, version or await _ack_version(db, period))
    if (period.fecha_fin - period.fecha_inicio).days != 6:
        raise HTTPException(status_code=400, detail="El acuse para firma es de una sola semana; este periodo no es semanal.")
    acks = await acks_for(db, period.id, snap.version)
    empresa = await get_company_data(db)
    # Cierres anteriores no guardaban el puesto: se completa con el dato actual del trabajador.
    extras = {u.pin: {"puesto": u.puesto, "curp": u.curp} for u in (await db.execute(
        select(BiometricUser).where(BiometricUser.is_active.is_(True)))).scalars().all()}
    pdf = build_acuses_pdf(snap, pin, acks, empresa, extras)
    name = f"acuses_{period.fecha_inicio.isoformat()}_v{snap.version}{'_' + pin[0] if pin and len(pin) == 1 else ''}.pdf"
    return Response(content=pdf, media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="{name}"'})


@router.put("/payroll-periods/{period_id}/acuses/{pin}")
async def capture_ack(
    period_id: uuid.UUID,
    pin: str,
    payload: AckIn,
    db: AsyncSession = Depends(get_db),
    current_user: UserProfile = Depends(require_permission("payroll", "update")),
):
    """Registra el resultado del acuse impreso (conforme, con observaciones o negativa a firmar)."""
    period = await _period(db, period_id)
    ack_version = await _ack_version(db, period)
    if not ack_version:
        raise HTTPException(status_code=409, detail="La semana no se ha publicado.")
    ack = (await db.execute(select(PayrollAcknowledgment).where(
        PayrollAcknowledgment.period_id == period.id, PayrollAcknowledgment.version == ack_version,
        PayrollAcknowledgment.pin == pin))).scalar_one_or_none()
    if not ack:
        raise HTTPException(status_code=404, detail="No hay acuse para ese trabajador en la versión vigente.")
    if payload.status == "firmado_con_observaciones" and not (payload.observaciones or "").strip():
        raise HTTPException(status_code=422, detail="Capture las observaciones escritas por el trabajador.")
    ack.status = payload.status
    ack.observaciones = (payload.observaciones or "").strip() or None
    ack.capturado_por = current_user.full_name or current_user.username
    ack.capturado_at = datetime.now(timezone.utc)
    reclamacion = None
    # Firmar "con observaciones" es reclamar: queda como reclamación que RRHH debe resolver antes del cierre.
    if ack.status == "firmado_con_observaciones" and period.status == "publicado":
        from app.models.prenomina import CorrectionRequest
        from app.services import corrections as corr_svc
        ya = (await db.execute(select(CorrectionRequest.folio).where(
            CorrectionRequest.period_id == period.id, CorrectionRequest.origen == "acuse",
            CorrectionRequest.pin == pin, CorrectionRequest.version == ack_version))).scalars().first()
        if not ya:
            worker = (await db.execute(select(BiometricUser).where(BiometricUser.pin == pin))).scalars().first()
            try:
                c = await corr_svc.create(
                    db, period, origen="acuse", pin=pin, tipo="otro", motivo=ack.observaciones,
                    solicitado_por=worker.nombre_completo if worker else None, referencia={"folio_acuse": ack.folio},
                    capturado_por=ack.capturado_por)
                reclamacion = c.folio
            except corr_svc.CorrectionError:
                pass  # fuera de plazo: el acuse queda con sus observaciones
        else:
            reclamacion = ya
    await db.commit()
    return {"pin": pin, "folio": ack.folio, "estatus": ack.status, "reclamacion": reclamacion}


# ------------------------------------------------------------------ destinos webhook
class WebhookIn(BaseModel):
    nombre: str = Field(..., min_length=2, max_length=100)
    url: HttpUrl
    secreto: Optional[str] = Field(None, min_length=16, max_length=200, description="Secreto HMAC; si se omite al editar, se conserva")
    cabeceras: Optional[Dict[str, str]] = Field(None, description="Cabeceras extra, p. ej. Authorization de Frappe")
    eventos: List[str] = Field(default_factory=lambda: list(ALL_EVENTS))
    activo: bool = True

    @field_validator("eventos")
    @classmethod
    def _events(cls, v):
        bad = [e for e in v if e not in ALL_EVENTS]
        if bad or not v:
            raise ValueError(f"Eventos válidos: {', '.join(ALL_EVENTS)}")
        return v


def _ep_out(ep: WebhookEndpoint) -> dict:
    return {"id": str(ep.id), "nombre": ep.nombre, "url": ep.url, "eventos": ep.eventos, "activo": ep.activo,
            "tiene_cabeceras": bool(ep.headers_enc), "creado_en": ep.created_at}


@router.get("/integraciones/webhooks")
async def list_webhooks(db: AsyncSession = Depends(get_db), _: UserProfile = Depends(require_permission("payroll", "read"))):
    return [_ep_out(e) for e in (await db.execute(select(WebhookEndpoint).order_by(WebhookEndpoint.nombre))).scalars().all()]


@router.post("/integraciones/webhooks", status_code=201)
async def create_webhook(payload: WebhookIn, db: AsyncSession = Depends(get_db),
                         _: UserProfile = Depends(require_permission("security", "update"))):
    if not payload.secreto:
        raise HTTPException(status_code=422, detail="El secreto HMAC es obligatorio (mínimo 16 caracteres).")
    ep = WebhookEndpoint(
        id=uuid.uuid4(), nombre=payload.nombre, url=str(payload.url), secret_enc=encrypt_secret(payload.secreto),
        headers_enc=encrypt_secret(json.dumps(payload.cabeceras)) if payload.cabeceras else None,
        eventos=payload.eventos, activo=payload.activo,
    )
    db.add(ep)
    await db.commit()
    return _ep_out(ep)


@router.put("/integraciones/webhooks/{endpoint_id}")
async def update_webhook(endpoint_id: uuid.UUID, payload: WebhookIn, db: AsyncSession = Depends(get_db),
                         _: UserProfile = Depends(require_permission("security", "update"))):
    ep = await db.get(WebhookEndpoint, endpoint_id)
    if not ep:
        raise HTTPException(status_code=404, detail="Destino no encontrado.")
    ep.nombre, ep.url, ep.eventos, ep.activo = payload.nombre, str(payload.url), payload.eventos, payload.activo
    if payload.secreto:
        ep.secret_enc = encrypt_secret(payload.secreto)
    if payload.cabeceras is not None:
        ep.headers_enc = encrypt_secret(json.dumps(payload.cabeceras)) if payload.cabeceras else None
    await db.commit()
    return _ep_out(ep)


@router.post("/integraciones/webhooks/{endpoint_id}/probar")
async def test_webhook(endpoint_id: uuid.UUID, db: AsyncSession = Depends(get_db),
                       _: UserProfile = Depends(require_permission("security", "update"))):
    """Envía un evento `ping` firmado para comprobar URL, autenticación y verificación de firma."""
    import time
    from app.services.webhooks import decrypt_secret, endpoint_headers
    ep = await db.get(WebhookEndpoint, endpoint_id)
    if not ep:
        raise HTTPException(status_code=404, detail="Destino no encontrado.")
    body = canonical_json({"evento": "ping", "enviado_en": datetime.now(timezone.utc).isoformat()})
    ts = str(int(time.time()))
    headers = {"Content-Type": "application/json; charset=utf-8", "X-ADMS-Event": "ping", "X-ADMS-Timestamp": ts,
               "X-ADMS-Signature": "sha256=" + sign(decrypt_secret(ep.secret_enc) or "", ts, body), **endpoint_headers(ep)}
    try:
        async with httpx.AsyncClient(timeout=15.0) as c:
            r = await c.post(ep.url, content=body.encode("utf-8"), headers=headers)
        return {"ok": 200 <= r.status_code < 300, "http": r.status_code, "respuesta": r.text[:500]}
    except httpx.HTTPError as exc:
        return {"ok": False, "http": None, "respuesta": f"{type(exc).__name__}: {exc}"}


# ------------------------------------------------------------------ conceptos y empresa
class ConceptIn(BaseModel):
    nombre: Optional[str] = Field(None, max_length=150)
    tipo: Optional[str] = None
    clave_externa: Optional[str] = Field(None, max_length=60)
    activo: Optional[bool] = None

    @field_validator("tipo")
    @classmethod
    def _tipo(cls, v):
        if v is not None and v not in ("percepcion", "deduccion", "informativo"):
            raise ValueError("tipo debe ser percepcion, deduccion o informativo")
        return v


@router.get("/prenomina/conceptos")
async def list_concepts(db: AsyncSession = Depends(get_db), _: UserProfile = Depends(require_permission("payroll", "read"))):
    rows = (await db.execute(select(PayrollConcept).order_by(PayrollConcept.orden))).scalars().all()
    return [{"codigo": r.codigo, "nombre": r.nombre, "tipo": r.tipo, "unidad": r.unidad,
             "clave_externa": r.clave_externa, "activo": r.activo} for r in rows]


@router.put("/prenomina/conceptos/{codigo}")
async def update_concept(codigo: str, payload: ConceptIn, db: AsyncSession = Depends(get_db),
                         _: UserProfile = Depends(require_permission("payroll", "update"))):
    c = await db.get(PayrollConcept, codigo)
    if not c:
        raise HTTPException(status_code=404, detail="Concepto no encontrado.")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(c, k, v)
    await db.commit()
    return {"codigo": c.codigo, "nombre": c.nombre, "tipo": c.tipo, "unidad": c.unidad,
            "clave_externa": c.clave_externa, "activo": c.activo}


EMPRESA_CAMPOS = ("empresa_nombre", "empresa_rfc", "empresa_registro_patronal", "centro_trabajo", "centro_domicilio",
                  "privacidad_responsable", "privacidad_correo", "privacidad_telefono")


class CompanyIn(BaseModel):
    """Datos del patrón y del centro de trabajo (Disposiciones STPS: datos mínimos del registro)."""
    empresa_nombre: str = Field(..., min_length=1, max_length=200)          # nombre o razón social
    empresa_rfc: Optional[str] = Field(None, max_length=13)
    empresa_registro_patronal: Optional[str] = Field(None, max_length=11)
    centro_trabajo: Optional[str] = Field(None, max_length=200)
    centro_domicilio: Optional[str] = Field(None, max_length=300)
    # Aviso de privacidad (LFPDPPP art. 29): quién atiende las solicitudes de datos personales
    privacidad_responsable: Optional[str] = Field(None, max_length=200)
    privacidad_correo: Optional[str] = Field(None, max_length=200)
    privacidad_telefono: Optional[str] = Field(None, max_length=50)

    @field_validator("empresa_rfc")
    @classmethod
    def _rfc(cls, v):
        if v is None or not v.strip():
            return None
        v = v.strip().upper()
        if not re.fullmatch(r"[A-ZÑ&]{3,4}\d{6}[A-Z0-9]{3}", v):
            raise ValueError("RFC inválido: 12 caracteres (persona moral) o 13 (persona física).")
        return v

    @field_validator("empresa_registro_patronal")
    @classmethod
    def _rp(cls, v):
        if v is None or not v.strip():
            return None
        v = v.strip().upper().replace("-", "").replace(" ", "")
        if not re.fullmatch(r"[A-Z0-9]{11}", v):
            raise ValueError("Registro patronal del IMSS inválido: 11 caracteres.")
        return v


async def get_company_data(db: AsyncSession) -> dict:
    return {k: (await get_setting(db, k, "")) or "" for k in EMPRESA_CAMPOS}


@router.get("/settings/empresa")
async def get_company(db: AsyncSession = Depends(get_db), _: UserProfile = Depends(require_permission("payroll", "read"))):
    return await get_company_data(db)


@router.put("/settings/empresa")
async def put_company(payload: CompanyIn, db: AsyncSession = Depends(get_db),
                      current_user: UserProfile = Depends(require_permission("payroll", "update"))):
    data = payload.model_dump()
    for k in EMPRESA_CAMPOS:
        v = data.get(k)
        await set_setting(db, k, (v.strip() if isinstance(v, str) else v) or "", current_user.username)
    await db.commit()
    return await get_company_data(db)
