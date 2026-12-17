"""
Entrega de la pre-nómina al sistema de nómina por webhook (HTTP POST JSON firmado).

Cabeceras enviadas:
  Content-Type: application/json; charset=utf-8
  X-ADMS-Event: prenomina.tiempos | prenomina.incidencias | prenomina.cierre | correccion.resuelta | ping
  X-ADMS-Delivery: <uuid de la entrega>
  X-ADMS-Timestamp: <segundos unix>
  X-ADMS-Signature: sha256=<HMAC-SHA256(secret, f"{timestamp}.{cuerpo}")>
  Idempotency-Key: <periodo>:<version>:<evento>  ó  correccion:<solicitud_id>:resuelta  (ignorar duplicados)
  + cabeceras adicionales configuradas (p. ej. Authorization: token api_key:api_secret de Frappe)

El cuerpo es el JSON canónico (claves ordenadas, sin espacios) y es idéntico en cada reintento.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import time
import uuid
from datetime import datetime, timedelta, timezone
from typing import Dict, Iterable, Optional

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.hoy import MX
from app.core.crypto import decrypt_template, encrypt_template
from app.models.payroll_period import PayrollPeriod
from app.models.prenomina import CorrectionRequest, PayrollPeriodSnapshot, WebhookDelivery, WebhookEndpoint
from app.services.prenomina import DATA_EVENTS, EVENT_CIERRE, EVENT_CORRECCION, canonical_json, event_bodies, sha256_hex

RETRY_SCHEDULE_MIN = [1, 5, 15, 60, 180, 360, 720, 1440]  # minutos entre intentos
MAX_ATTEMPTS = len(RETRY_SCHEDULE_MIN) + 1


def sign(secret: str, timestamp: str, body: str) -> str:
    return hmac.new(secret.encode("utf-8"), f"{timestamp}.{body}".encode("utf-8"), hashlib.sha256).hexdigest()


def encrypt_secret(value: str) -> str:
    return encrypt_template(value)


def decrypt_secret(value: Optional[str]) -> Optional[str]:
    return decrypt_template(value) if value else None


def endpoint_headers(ep: WebhookEndpoint) -> Dict[str, str]:
    raw = decrypt_secret(ep.headers_enc)
    if not raw:
        return {}
    data = json.loads(raw)
    return {str(k): str(v) for k, v in data.items()}


def build_body(snapshot: PayrollPeriodSnapshot, evento: str, previous_version: Optional[int]) -> str:
    payload = json.loads(snapshot.payload)
    bodies = event_bodies(payload, snapshot.payload_hash, previous_version)
    return canonical_json(bodies[evento])


async def previous_version_for(db: AsyncSession, snapshot: PayrollPeriodSnapshot) -> Optional[int]:
    return snapshot.version - 1 if snapshot.version > 1 else None


async def create_deliveries(db: AsyncSession, period: PayrollPeriod, snapshot: PayrollPeriodSnapshot,
                            eventos: Iterable[str]) -> list:
    """Crea (sin enviar) una entrega por endpoint activo y evento suscrito, de los `eventos` dados."""
    eps = (await db.execute(select(WebhookEndpoint).where(WebhookEndpoint.activo.is_(True)))).scalars().all()
    prev = await previous_version_for(db, snapshot)
    wanted = set(eventos)
    created = []
    for ep in eps:
        for ev in ep.eventos or []:
            if ev not in wanted:
                continue
            key = f"{period.id}:{snapshot.version}:{ev}"
            exists = (await db.execute(select(WebhookDelivery.id).where(
                WebhookDelivery.endpoint_id == ep.id, WebhookDelivery.idempotency_key == key))).first()
            if exists:
                continue
            body = build_body(snapshot, ev, prev)
            d = WebhookDelivery(
                id=uuid.uuid4(), endpoint_id=ep.id, period_id=period.id, snapshot_id=snapshot.id,
                version=snapshot.version, evento=ev, idempotency_key=key, body_hash=sha256_hex(body),
                status="pendiente", next_attempt_at=datetime.now(timezone.utc),
            )
            db.add(d)
            created.append(d)
    await db.flush()
    return created


async def create_correction_deliveries(db: AsyncSession, corr: CorrectionRequest) -> list:
    """Respuesta `correccion.resuelta` a cada destino suscrito (solo reclamaciones hechas desde Frappe)."""
    if not corr.solicitud_id or not corr.resolucion:
        return []
    snap = (await db.execute(select(PayrollPeriodSnapshot).where(
        PayrollPeriodSnapshot.period_id == corr.period_id, PayrollPeriodSnapshot.version == corr.version))).scalar_one()
    eps = (await db.execute(select(WebhookEndpoint).where(WebhookEndpoint.activo.is_(True)))).scalars().all()
    key = f"correccion:{corr.solicitud_id}:resuelta"
    created = []
    for ep in eps:
        if EVENT_CORRECCION not in (ep.eventos or []):
            continue
        d = WebhookDelivery(
            id=uuid.uuid4(), endpoint_id=ep.id, period_id=corr.period_id, snapshot_id=snap.id, version=corr.version,
            evento=EVENT_CORRECCION, idempotency_key=key, body_hash=sha256_hex(corr.resolucion),
            status="pendiente", next_attempt_at=datetime.now(timezone.utc), correction_id=corr.id,
        )
        db.add(d)
        created.append(d)
    await db.flush()
    return created


def cierre_body(snapshot: PayrollPeriodSnapshot, cerrada_en: datetime) -> str:
    """`prenomina.cierre`: la versión indicada es la definitiva; la nómina ya puede tomarla."""
    payload = json.loads(snapshot.payload)
    return canonical_json({
        "esquema": payload["esquema"],
        "evento": EVENT_CIERRE,
        "periodo_id": payload["periodo"]["id"],
        "periodo": payload["periodo"],
        "version": snapshot.version,
        "documento_sha256": snapshot.payload_hash,
        "cerrada_en": cerrada_en.astimezone(MX).replace(microsecond=0).isoformat(),
    })


async def create_cierre_deliveries(db: AsyncSession, period: PayrollPeriod, snapshot: PayrollPeriodSnapshot,
                                   cerrada_en: datetime) -> list:
    """Un `prenomina.cierre` por destino suscrito. Se envía después de los datos de esa versión."""
    eps = (await db.execute(select(WebhookEndpoint).where(WebhookEndpoint.activo.is_(True)))).scalars().all()
    body = cierre_body(snapshot, cerrada_en)
    key = f"{period.id}:{snapshot.version}:{EVENT_CIERRE}"
    created = []
    for ep in eps:
        if EVENT_CIERRE not in (ep.eventos or []):
            continue
        if (await db.execute(select(WebhookDelivery.id).where(
                WebhookDelivery.endpoint_id == ep.id, WebhookDelivery.idempotency_key == key))).first():
            continue
        d = WebhookDelivery(
            id=uuid.uuid4(), endpoint_id=ep.id, period_id=period.id, snapshot_id=snapshot.id, version=snapshot.version,
            evento=EVENT_CIERRE, idempotency_key=key, body_hash=sha256_hex(body), body=body,
            status="pendiente", next_attempt_at=datetime.now(timezone.utc),
        )
        db.add(d)
        created.append(d)
    await db.flush()
    return created


async def _data_pending(db: AsyncSession, d: WebhookDelivery) -> bool:
    """¿Quedan sin entregar los datos (tiempos/incidencias) de la versión que este cierre confirma?"""
    rows = (await db.execute(select(WebhookDelivery.status).where(
        WebhookDelivery.endpoint_id == d.endpoint_id, WebhookDelivery.period_id == d.period_id,
        WebhookDelivery.version == d.version, WebhookDelivery.evento.in_(DATA_EVENTS)))).scalars().all()
    return any(s != "enviado" for s in rows)


async def _delivery_body(db: AsyncSession, d: WebhookDelivery) -> str:
    if d.body is not None:
        return d.body
    if d.correction_id:
        corr = await db.get(CorrectionRequest, d.correction_id)
        return corr.resolucion or ""
    snap = await db.get(PayrollPeriodSnapshot, d.snapshot_id)
    return build_body(snap, d.evento, await previous_version_for(db, snap))


async def deliver(db: AsyncSession, delivery_id: uuid.UUID, client: Optional[httpx.AsyncClient] = None) -> WebhookDelivery:
    d = await db.get(WebhookDelivery, delivery_id)
    if d is None or d.status == "enviado":
        return d
    ep = await db.get(WebhookEndpoint, d.endpoint_id)
    if d.evento == EVENT_CIERRE and await _data_pending(db, d):
        # El cierre nunca llega antes que los datos que confirma: se reintenta sin contar intento.
        d.next_attempt_at = datetime.now(timezone.utc) + timedelta(minutes=2)
        d.last_error = "En espera: primero deben entregarse tiempos e incidencias de esta versión."
        await db.commit()
        return d
    body = await _delivery_body(db, d)
    if sha256_hex(body) != d.body_hash:
        d.status = "error"
        d.last_error = "El cuerpo reconstruido no coincide con el registrado (versión alterada)."
        d.next_attempt_at = None
        await db.commit()
        return d

    ts = str(int(time.time()))
    headers = {
        "Content-Type": "application/json; charset=utf-8",
        "X-ADMS-Event": d.evento,
        "X-ADMS-Delivery": str(d.id),
        "X-ADMS-Timestamp": ts,
        "X-ADMS-Signature": "sha256=" + sign(decrypt_secret(ep.secret_enc) or "", ts, body),
        "Idempotency-Key": d.idempotency_key,
        **endpoint_headers(ep),
    }
    d.attempts += 1
    own_client = client is None
    client = client or httpx.AsyncClient(timeout=30.0)
    try:
        r = await client.post(ep.url, content=body.encode("utf-8"), headers=headers)
        d.response_status = r.status_code
        d.response_body = r.text[:2000]
        if 200 <= r.status_code < 300:
            d.status = "enviado"
            d.delivered_at = datetime.now(timezone.utc)
            d.last_error = None
            d.next_attempt_at = None
        else:
            _schedule_retry(d, f"HTTP {r.status_code}")
    except httpx.HTTPError as exc:
        _schedule_retry(d, f"{type(exc).__name__}: {exc}")
    finally:
        if own_client:
            await client.aclose()

    await _refresh_period_sent(db, d.period_id, d.version)
    await db.commit()
    return d


def _schedule_retry(d: WebhookDelivery, error: str) -> None:
    d.last_error = error[:2000]
    if d.attempts >= MAX_ATTEMPTS:
        d.status = "error"
        d.next_attempt_at = None
    else:
        d.status = "reintentando"
        d.next_attempt_at = datetime.now(timezone.utc) + timedelta(minutes=RETRY_SCHEDULE_MIN[d.attempts - 1])


async def _refresh_period_sent(db: AsyncSession, period_id, version: int) -> None:
    await db.flush()  # la sesión del worker no hace autoflush
    period = await db.get(PayrollPeriod, period_id)
    if period is None or period.version != version or period.status not in ("cerrado", "enviado"):
        return
    rows = (await db.execute(select(WebhookDelivery.status).where(
        WebhookDelivery.period_id == period_id, WebhookDelivery.version == version,
        WebhookDelivery.correction_id.is_(None)))).scalars().all()
    if rows and all(s == "enviado" for s in rows):
        period.status = "enviado"
        period.enviado_at = datetime.now(timezone.utc)
