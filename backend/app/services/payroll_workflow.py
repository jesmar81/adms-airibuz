"""
Flujo semanal de la pre-nómina (antes de que la nómina se genere en Frappe):

  abierto ──publicar──▶ publicado ──(plazo de reclamaciones)──▶ cerrado ──(entregas OK)──▶ enviado

1. PUBLICAR (RRHH, terminada la semana): versión congelada; se envían `prenomina.tiempos` y
   `prenomina.incidencias` para que el trabajador vea su semana en Frappe (que todavía NO la paga), y
   ese día se imprimen los acuses.
2. RECLAMACIONES: el trabajador tiene `dias_reclamacion` días naturales (2) desde la publicación para
   reclamar, en persona, anotándolo en el acuse o desde el portal de Frappe. Si una corrección cambia
   tiempos, RRHH publica una versión corregida (reemplaza a la anterior). Un administrador puede
   extender el plazo.
3. CIERRE AUTOMÁTICO: el primer día hábil (ni domingo ni festivo del catálogo) después del plazo, a la
   `hora_cierre`. Publicada el lunes → se cierra el miércoles; si el miércoles es festivo, el jueves.
   No cierra si queda una reclamación o un pendiente sin resolver: lo anota en `cierre_bloqueo` y lo
   reintenta. Si los datos cambiaron desde la última versión publicada, primero publica la versión
   final; después envía `prenomina.cierre` (versión y documento_sha256): hasta entonces Frappe no
   toma la semana para la nómina.

El flujo está apagado hasta que un administrador lo activa, y no puede activarse antes de
`REGISTRO_INICIO` (lunes 4 de enero de 2027): los tiempos cuentan para nómina desde esa semana.
"""
from __future__ import annotations

import uuid
from datetime import date, datetime, time, timedelta, timezone
from typing import Iterable, List, Optional, Tuple

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.hoy import MX, ahora_mx, hoy_mx
from app.models.payroll_period import PayrollPeriod
from app.services.app_settings import get_setting, set_setting

KEY_FLUJO = "prenomina_flujo"
DEFAULT_DIAS_RECLAMACION = 2
DEFAULT_HORA_CIERRE = "09:00"


class FlujoError(Exception):
    """Acción no permitida en el flujo; el mensaje es para el usuario."""

    def __init__(self, mensaje: str, status_code: int = 409, detalle: Optional[list] = None):
        super().__init__(mensaje)
        self.mensaje = mensaje
        self.status_code = status_code
        self.detalle = detalle


# ------------------------------------------------------------------ parámetros
def registro_inicio() -> date:
    return settings.REGISTRO_INICIO


async def get_flujo(db: AsyncSession) -> dict:
    raw = await get_setting(db, KEY_FLUJO, {}) or {}
    inicio = registro_inicio()
    try:
        dias = int(raw.get("dias_reclamacion", DEFAULT_DIAS_RECLAMACION))
    except (TypeError, ValueError):
        dias = DEFAULT_DIAS_RECLAMACION
    return {
        "activo": bool(raw.get("activo", False)),
        "activado_por": raw.get("activado_por"),
        "activado_at": raw.get("activado_at"),
        "registro_inicio": inicio.isoformat(),
        "puede_activar": hoy_mx() >= inicio,
        "dias_reclamacion": dias if 1 <= dias <= 7 else DEFAULT_DIAS_RECLAMACION,
        "hora_cierre": raw.get("hora_cierre") or DEFAULT_HORA_CIERRE,
    }


async def set_flujo(db: AsyncSession, actor: str, *, activo: Optional[bool] = None,
                    dias_reclamacion: Optional[int] = None, hora_cierre: Optional[str] = None) -> dict:
    cur = await get_flujo(db)
    data = {k: cur[k] for k in ("activo", "activado_por", "activado_at", "dias_reclamacion", "hora_cierre")}
    if activo is True and not cur["activo"]:
        if hoy_mx() < registro_inicio():
            raise FlujoError(f"El flujo de pre-nómina solo puede activarse a partir del "
                             f"{registro_inicio().strftime('%d/%m/%Y')}.")
        data.update(activo=True, activado_por=actor, activado_at=ahora_mx().isoformat())
    elif activo is False and cur["activo"]:
        data.update(activo=False, activado_por=actor, activado_at=ahora_mx().isoformat())
    if dias_reclamacion is not None:
        if not 1 <= dias_reclamacion <= 7:
            raise FlujoError("El plazo de reclamación debe ser de 1 a 7 días.", 422)
        data["dias_reclamacion"] = dias_reclamacion
    if hora_cierre is not None:
        _parse_hora(hora_cierre)
        data["hora_cierre"] = hora_cierre
    await set_setting(db, KEY_FLUJO, data, actor)
    await db.commit()
    return await get_flujo(db)


def _parse_hora(v: str) -> time:
    try:
        h, m = v.split(":")
        return time(int(h), int(m))
    except (ValueError, AttributeError):
        raise FlujoError("Hora de cierre inválida; use HH:MM.", 422)


# ------------------------------------------------------------------ fechas (función pura)
def plazos(publicado: date, dias: int, hora_cierre: time, inhabiles: Iterable[date]) -> Tuple[datetime, datetime]:
    """(reclamaciones_hasta, cierre_programado) en hora de México.

    El trabajador reclama durante `dias` días naturales contando el de la publicación: publicada el
    lunes con 2 días → puede reclamar lunes y martes (hasta el miércoles 00:00). El cierre es el primer
    día que no sea domingo ni festivo a partir de ese día, a la hora de cierre.
    """
    fin = publicado + timedelta(days=dias)
    hasta = datetime.combine(fin, time.min, tzinfo=MX)
    no = set(inhabiles)
    d = fin
    while d in no or d.isoweekday() == 7:
        d += timedelta(days=1)
    cierre = datetime.combine(d, hora_cierre, tzinfo=MX)
    return hasta, max(cierre, hasta)


async def _festivos(db: AsyncSession, desde: date, dias: int = 21) -> List[date]:
    from app.models.holiday import Holiday
    return list((await db.execute(select(Holiday.fecha).where(
        Holiday.fecha >= desde, Holiday.fecha <= desde + timedelta(days=dias)))).scalars().all())


# ------------------------------------------------------------------ acciones
async def _recalcular(db: AsyncSession, period: PayrollPeriod) -> None:
    from app.workers.tasks import summary_calculator
    f = period.fecha_inicio
    while f <= period.fecha_fin:
        await summary_calculator.calculate_daily_summary_async(f)
        f += timedelta(days=1)
    db.expire_all()
    await db.refresh(period)


async def _congelar(db: AsyncSession, period: PayrollPeriod, actor: str, estado: str) -> tuple:
    """Congela una nueva versión inmutable del periodo con el estado dado."""
    from app.models.prenomina import PayrollPeriodSnapshot
    from app.services.app_settings import get_week_start
    from app.services.prenomina import build_period_payload, canonical_json, sha256_hex

    version = (period.version or 0) + 1
    payload = await build_period_payload(db, period, version, await get_week_start(db), actor)
    payload["periodo"].update({
        "estado": estado,
        "publicado_at": period.publicado_at.astimezone(MX).isoformat() if period.publicado_at else None,
        "reclamaciones_hasta": period.reclamaciones_hasta.astimezone(MX).isoformat() if period.reclamaciones_hasta else None,
        "cierre_programado": period.cierre_programado.astimezone(MX).isoformat() if period.cierre_programado else None,
    })
    documento = canonical_json(payload)
    snapshot = PayrollPeriodSnapshot(
        id=uuid.uuid4(), period_id=period.id, version=version, payload=documento,
        payload_hash=sha256_hex(documento), empleados=len(payload["empleados"]), created_by=actor,
    )
    db.add(snapshot)
    period.version = version
    await db.flush()
    return snapshot, payload


async def _verificar_activo(db: AsyncSession, period: PayrollPeriod) -> dict:
    flujo = await get_flujo(db)
    if not flujo["activo"]:
        raise FlujoError(f"El flujo de pre-nómina está desactivado. Se activa a partir del "
                         f"{registro_inicio().strftime('%d/%m/%Y')} en Cumplimiento → Flujo de pre-nómina.")
    if period.fecha_inicio < registro_inicio():
        raise FlujoError(f"Los tiempos cuentan para nómina desde la semana del "
                         f"{registro_inicio().strftime('%d/%m/%Y')}; esta semana es anterior.")
    return flujo


async def _publicar_version(db: AsyncSession, period: PayrollPeriod, actor: str, estado: str = "publicado") -> list:
    from app.services.prenomina import DATA_EVENTS
    from app.services.webhooks import create_deliveries
    snapshot, payload = await _congelar(db, period, actor, estado)
    deliveries = await create_deliveries(db, period, snapshot, DATA_EVENTS)
    return [snapshot, payload, deliveries]


async def publicar(db: AsyncSession, period: PayrollPeriod, actor: str) -> PayrollPeriod:
    """Primera publicación de la semana, o versión corregida mientras sigue publicada."""
    from app.services.acknowledgments import create_acknowledgments
    from app.services.prenomina import blocking_issues
    from app.workers import dispatch

    flujo = await _verificar_activo(db, period)
    if period.status not in ("abierto", "publicado"):
        raise FlujoError(f"La semana ya está '{period.status}'.")
    if hoy_mx() <= period.fecha_fin:
        raise FlujoError(f"La semana termina el {period.fecha_fin.strftime('%d/%m/%Y')}; se publica después.")
    corregida = period.status == "publicado"

    await _recalcular(db, period)
    issues = await blocking_issues(db, period)
    if issues:
        raise FlujoError(f"No se puede publicar: {len(issues)} pendiente(s) por resolver.", 400, issues)

    if corregida:
        if not await _datos_cambiaron(db, period):
            raise FlujoError("No hay cambios desde la versión publicada; no hace falta una versión corregida.")
    else:
        ahora = ahora_mx()
        hasta, cierre = plazos(ahora.date(), flujo["dias_reclamacion"], _parse_hora(flujo["hora_cierre"]),
                               await _festivos(db, ahora.date()))
        period.publicado_por = actor
        period.publicado_at = ahora.astimezone(timezone.utc)
        period.reclamaciones_hasta = hasta
        period.cierre_programado = cierre
    period.cierre_bloqueo = None
    snapshot, payload, deliveries = await _publicar_version(db, period, actor)
    period.status = "publicado"
    if not corregida:
        await create_acknowledgments(db, period, snapshot, payload)
    await db.commit()
    await db.refresh(period)
    for d in deliveries:
        dispatch.enqueue("deliver_webhook_task", str(d.id))
    dispatch.enqueue("integrity_seal_now_task", "publicacion_periodo")
    return period


async def _datos_cambiaron(db: AsyncSession, period: PayrollPeriod) -> bool:
    """Compara lo que importa a la nómina contra la última versión publicada."""
    import json
    from app.models.prenomina import PayrollPeriodSnapshot
    from app.services.app_settings import get_week_start
    from app.services.prenomina import build_period_payload, data_fingerprint
    last = (await db.execute(select(PayrollPeriodSnapshot).where(
        PayrollPeriodSnapshot.period_id == period.id, PayrollPeriodSnapshot.version == period.version))).scalar_one_or_none()
    if last is None:
        return True
    actual = await build_period_payload(db, period, period.version, await get_week_start(db))
    return data_fingerprint(actual) != data_fingerprint(json.loads(last.payload))


async def extender_plazo(db: AsyncSession, period: PayrollPeriod, hasta: date, motivo: str, actor: str) -> PayrollPeriod:
    """Un administrador extiende el plazo de reclamaciones hasta el fin del día `hasta`."""
    flujo = await get_flujo(db)
    if period.status != "publicado":
        raise FlujoError("Solo se extiende el plazo de una semana publicada.")
    nuevo = datetime.combine(hasta + timedelta(days=1), time.min, tzinfo=MX)
    if period.reclamaciones_hasta and nuevo <= period.reclamaciones_hasta:
        raise FlujoError("La nueva fecha debe ser posterior al plazo actual.", 422)
    _, cierre = plazos(hasta + timedelta(days=1), 0, _parse_hora(flujo["hora_cierre"]), await _festivos(db, hasta))
    period.reclamaciones_hasta = nuevo
    period.cierre_programado = cierre
    period.cierre_bloqueo = None
    nota = f"Plazo de reclamaciones extendido al {hasta.strftime('%d/%m/%Y')} por {actor}: {motivo.strip()}"
    period.notas = f"{period.notas} | {nota}" if period.notas else nota
    await db.commit()
    await db.refresh(period)
    return period


async def reclamaciones_pendientes(db: AsyncSession, period_id) -> int:
    from app.models.prenomina import CorrectionRequest
    return (await db.execute(select(func.count()).select_from(CorrectionRequest).where(
        CorrectionRequest.period_id == period_id, CorrectionRequest.estatus == "pendiente"))).scalar_one()


async def cerrar(db: AsyncSession, period: PayrollPeriod, actor: str) -> PayrollPeriod:
    from app.models.prenomina import PayrollPeriodSnapshot
    from app.services.prenomina import blocking_issues
    from app.services.webhooks import create_cierre_deliveries
    from app.workers import dispatch

    await _verificar_activo(db, period)
    if period.status != "publicado":
        raise FlujoError("Solo se cierra una semana publicada (primero publíquela para revisión y firma).")
    if period.reclamaciones_hasta and datetime.now(timezone.utc) < period.reclamaciones_hasta:
        raise FlujoError("El plazo de reclamaciones de los trabajadores sigue abierto hasta el "
                         f"{period.reclamaciones_hasta.astimezone(MX).strftime('%d/%m/%Y %H:%M')}.")
    pend = await reclamaciones_pendientes(db, period.id)
    if pend:
        raise FlujoError(f"Hay {pend} reclamación(es) de trabajadores sin resolver.", 400,
                         [{"codigo": "RECLAMACION_PENDIENTE", "mensaje": f"{pend} reclamación(es) sin resolver."}])

    await _recalcular(db, period)
    issues = await blocking_issues(db, period)
    if issues:
        raise FlujoError(f"No se puede cerrar: {len(issues)} pendiente(s) por resolver.", 400, issues)

    deliveries = []
    if await _datos_cambiaron(db, period):
        # Hubo correcciones sin publicar: la versión final sale primero y el cierre la confirma.
        snapshot, _, deliveries = await _publicar_version(db, period, actor, "cerrado")
    else:
        snapshot = (await db.execute(select(PayrollPeriodSnapshot).where(
            PayrollPeriodSnapshot.period_id == period.id, PayrollPeriodSnapshot.version == period.version))).scalar_one()
    period.status = "cerrado"
    period.cerrado_por = actor
    period.cerrado_at = datetime.now(timezone.utc)
    period.cierre_bloqueo = None
    deliveries += await create_cierre_deliveries(db, period, snapshot, period.cerrado_at)
    await db.commit()
    await db.refresh(period)
    for d in deliveries:
        dispatch.enqueue("deliver_webhook_task", str(d.id))
    dispatch.enqueue("integrity_seal_now_task", "cierre_periodo")
    return period


async def cerrar_vencidos(db: AsyncSession) -> List[str]:
    """Cierra solas las semanas publicadas cuyo cierre programado ya llegó. Devuelve un resumen."""
    if not (await get_flujo(db))["activo"]:
        return []
    ids = (await db.execute(select(PayrollPeriod.id).where(
        PayrollPeriod.status == "publicado",
        PayrollPeriod.cierre_programado <= datetime.now(timezone.utc)))).scalars().all()
    out = []
    for pid in ids:
        period = await db.get(PayrollPeriod, pid)
        try:
            await cerrar(db, period, "Cierre automático")
            out.append(f"{period.nombre}: cerrado")
        except FlujoError as e:
            await db.rollback()
            period = await db.get(PayrollPeriod, pid)
            motivo = e.mensaje
            if e.detalle:
                motivo += " " + "; ".join(
                    f"{i.get('pin') or ''} {i.get('fecha') or ''} {i.get('mensaje', '')}".strip() for i in e.detalle[:10])
            if period.cierre_bloqueo != motivo:
                period.cierre_bloqueo = motivo[:4000]
                await db.commit()
            out.append(f"{period.nombre}: bloqueado ({e.mensaje})")
    return out
