"""
Avisos operativos. Cada causa tiene una clave; mientras la causa siga, hay UNA alerta abierta.
Cuando la causa desaparece la alerta se cierra sola. Se avisa en pantalla y, si hay SMTP, por correo
(al abrir y al cerrar).

Causas revisadas cada minuto:
- reloj autorizado sin reportarse más de ALERTA_RELOJ_MINUTOS;
- respaldo diario fallido o con más de ALERTA_RESPALDO_HORAS de antigüedad;
- envíos a nómina (Frappe) en error definitivo.
"""
from __future__ import annotations

import json
import logging
import smtplib
import ssl
import uuid
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from pathlib import Path
from typing import Dict, List, Optional

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.hoy import MX
from app.models.device import Device
from app.models.prenomina import WebhookDelivery
from app.models.system_alert import SystemAlert

logger = logging.getLogger(__name__)


def _hora(dt: Optional[datetime]) -> str:
    return dt.astimezone(MX).strftime("%d/%m/%Y %H:%M") if dt else "nunca"


async def _causas_reloj(db: AsyncSession, now: datetime) -> Dict[str, dict]:
    limite = now - timedelta(minutes=settings.ALERTA_RELOJ_MINUTOS)
    devs = (await db.execute(select(Device).where(Device.authorization_status == "authorized"))).scalars().all()
    out = {}
    for d in devs:
        if d.last_seen is None or d.last_seen < limite:
            nombre = d.alias or d.device_name or d.sn
            out[f"reloj:{d.sn}"] = {
                "tipo": "reloj_desconectado", "nivel": "alta",
                "titulo": f"El reloj {nombre} no se reporta",
                "detalle": (f"Número de serie {d.sn}. Última comunicación: {_hora(d.last_seen)}. "
                            "Revisa luz, cable de red y la IP del servidor en el reloj. Las checadas quedan "
                            "guardadas en el reloj y se envían solas al reconectarse; si faltara alguna usa "
                            "«Recuperar checadas»."),
            }
    return out


def _causa_respaldo(now: datetime) -> Dict[str, dict]:
    f = Path(settings.RESPALDOS_DIR) / "ultimo_respaldo.json"
    if not Path(settings.RESPALDOS_DIR).is_dir():
        return {}                                 # el servicio de respaldo no está montado aquí
    try:
        info = json.loads(f.read_text())
        fecha = datetime.fromisoformat(info["fecha"])
    except FileNotFoundError:
        return {"respaldo": {"tipo": "respaldo", "nivel": "alta", "titulo": "No hay respaldos de la base",
                             "detalle": "El servicio de respaldo no ha generado ningún archivo. Revisa el contenedor adms_backup."}}
    except (ValueError, KeyError, OSError) as e:
        return {"respaldo": {"tipo": "respaldo", "nivel": "alta", "titulo": "No se pudo leer el estado del respaldo",
                             "detalle": str(e)[:300]}}
    if info.get("estado") != "ok":
        return {"respaldo": {"tipo": "respaldo", "nivel": "alta", "titulo": "Falló el respaldo diario",
                             "detalle": f"{_hora(fecha)}: {info.get('mensaje') or 'error'}"}}
    if now - fecha > timedelta(hours=settings.ALERTA_RESPALDO_HORAS):
        return {"respaldo": {"tipo": "respaldo", "nivel": "alta", "titulo": "El respaldo diario no se ha hecho",
                             "detalle": f"El último respaldo correcto es del {_hora(fecha)} ({info.get('archivo')})."}}
    return {}


async def _causa_envios(db: AsyncSession) -> Dict[str, dict]:
    n = (await db.execute(select(func.count()).select_from(WebhookDelivery)
                          .where(WebhookDelivery.status == "error"))).scalar_one()
    if not n:
        return {}
    return {"envios": {"tipo": "envio_nomina", "nivel": "media", "titulo": f"{n} envío(s) a nómina con error",
                       "detalle": "Revisa Cumplimiento → envíos y usa «Reintentar» cuando Frappe esté disponible."}}


async def _causa_consentimiento(db: AsyncSession) -> Dict[str, dict]:
    """Trabajadores activos con huella guardada y sin acuse de recibo del aviso de privacidad."""
    from app.models.fingerprint import Fingerprint
    from app.models.user import BiometricUser
    from app.services import privacy

    pins = set((await db.execute(select(BiometricUser.pin).join(Fingerprint, Fingerprint.biometric_user_id == BiometricUser.id)
                                 .where(BiometricUser.is_active.is_(True)))).scalars().all())
    if not pins:
        return {}
    est = await privacy.estados(db)
    sin = sorted((p for p in pins if not (est.get(p) and est[p].biometrico_reloj)), key=lambda x: (len(x), x))
    if not sin:
        return {}
    return {"consentimiento": {"tipo": "privacidad", "nivel": "media",
                               "titulo": f"{len(sin)} trabajador(es) con huella sin acuse de privacidad firmado",
                               "detalle": "PIN: " + ", ".join(sin[:30]) + (" …" if len(sin) > 30 else "") +
                                          ". Imprime el aviso y el formato en Cumplimiento → Privacidad y captura la firma."}}


async def revisar(db: AsyncSession, now: Optional[datetime] = None) -> dict:
    """Abre/cierra alertas según las causas actuales. Devuelve las que cambiaron (para avisar por correo)."""
    now = now or datetime.now(timezone.utc)
    causas: Dict[str, dict] = {}
    causas.update(await _causas_reloj(db, now))
    causas.update(_causa_respaldo(now))
    causas.update(await _causa_envios(db))
    causas.update(await _causa_consentimiento(db))

    abiertas = {a.clave: a for a in (await db.execute(
        select(SystemAlert).where(SystemAlert.cerrada_at.is_(None)))).scalars().all()}
    nuevas: List[SystemAlert] = []
    cerradas: List[SystemAlert] = []
    for clave, c in causas.items():
        a = abiertas.get(clave)
        if a is None:
            a = SystemAlert(id=uuid.uuid4(), clave=clave, abierta_at=now, **c)
            db.add(a)
            nuevas.append(a)
        else:
            a.titulo, a.detalle = c["titulo"], c["detalle"]
    for clave, a in abiertas.items():
        if clave not in causas:
            a.cerrada_at = now
            cerradas.append(a)
    await db.flush()
    return {"nuevas": nuevas, "cerradas": cerradas}


def _destinatarios() -> List[str]:
    return [x.strip() for x in settings.ALERTAS_EMAIL.split(",") if x.strip()]


def correo_configurado() -> bool:
    return bool(settings.SMTP_HOST and settings.SMTP_FROM and _destinatarios())


def enviar_correo(asunto: str, cuerpo: str) -> None:
    msg = EmailMessage()
    msg["Subject"] = asunto
    msg["From"] = settings.SMTP_FROM
    msg["To"] = ", ".join(_destinatarios())
    msg.set_content(cuerpo)
    ctx = ssl.create_default_context()
    if settings.SMTP_PORT == 465:
        with smtplib.SMTP_SSL(settings.SMTP_HOST, settings.SMTP_PORT, context=ctx, timeout=20) as s:
            if settings.SMTP_USER:
                s.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
            s.send_message(msg)
    else:
        with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=20) as s:
            if settings.SMTP_TLS:
                s.starttls(context=ctx)
            if settings.SMTP_USER:
                s.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
            s.send_message(msg)


async def notificar_pendientes(db: AsyncSession) -> int:
    """Manda por correo las aperturas y cierres aún no avisados. Si falla, se reintenta al minuto siguiente."""
    if not correo_configurado():
        return 0
    pend = (await db.execute(select(SystemAlert).where(
        (SystemAlert.notificada_apertura.is_(False)) |
        (SystemAlert.cerrada_at.is_not(None) & SystemAlert.notificada_cierre.is_(False))
    ).order_by(SystemAlert.abierta_at))).scalars().all()
    enviados = 0
    for a in pend:
        try:
            if not a.notificada_apertura:
                enviar_correo(f"[ADMS] {a.titulo}", f"{a.titulo}\n\n{a.detalle or ''}\n\nDesde: {_hora(a.abierta_at)}")
                a.notificada_apertura = True
                enviados += 1
            if a.cerrada_at is not None and not a.notificada_cierre:
                dur = int((a.cerrada_at - a.abierta_at).total_seconds() // 60)
                enviar_correo(f"[ADMS] Resuelto: {a.titulo}",
                              f"Se resolvió: {a.titulo}\n\nDe {_hora(a.abierta_at)} a {_hora(a.cerrada_at)} ({dur} min).")
                a.notificada_cierre = True
                enviados += 1
        except Exception as e:  # noqa: BLE001 - un correo fallido no debe tumbar la revisión
            logger.warning("No se pudo enviar el aviso por correo: %s", e)
            break
    return enviados


def out(a: SystemAlert) -> dict:
    return {"id": str(a.id), "tipo": a.tipo, "nivel": a.nivel, "titulo": a.titulo, "detalle": a.detalle,
            "abierta_at": a.abierta_at.isoformat(), "cerrada_at": a.cerrada_at.isoformat() if a.cerrada_at else None}
