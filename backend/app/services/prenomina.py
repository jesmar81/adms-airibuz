"""
Construcción de la pre-nómina de un periodo (semanal) para el sistema de nómina.

Produce un documento JSON canónico y determinista (claves ordenadas, sin espacios) del que se
calcula el SHA-256. Ese documento es la "versión" que se congela al cerrar el periodo, se sella,
se imprime en el acuse del trabajador y se envía por webhook. Todas las cantidades de tiempo van en
MINUTOS ENTEROS (sin horas decimales).

Regla de tiempo no laborado (empresa): dentro de la tolerancia no hay descuento; fuera de tolerancia
se descuenta TODO el retraso desde la hora de entrada, más las salidas anticipadas, menos la
reposición de tiempo autorizada. Todo el tiempo no laborado se descuenta.
"""
from __future__ import annotations

import hashlib
import json
from datetime import date, datetime, time, timedelta, timezone
from typing import Any, Dict, Iterable, List, Optional, Tuple
import zoneinfo

from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import labor_law as ll

MX = zoneinfo.ZoneInfo("America/Mexico_City")
SCHEMA = "adms.prenomina.v1"
EVENT_TIEMPOS = "prenomina.tiempos"          # cada versión publicada: detalle para el trabajador (informativo)
EVENT_INCIDENCIAS = "prenomina.incidencias"  # cada versión publicada: lo único que mueve dinero
EVENT_CIERRE = "prenomina.cierre"            # cierre definitivo: la nómina ya puede tomar esa versión
EVENT_CORRECCION = "correccion.resuelta"     # respuesta a una reclamación hecha desde Frappe
ALL_EVENTS = (EVENT_TIEMPOS, EVENT_INCIDENCIAS, EVENT_CIERRE, EVENT_CORRECCION)
PERIOD_EVENTS = (EVENT_TIEMPOS, EVENT_INCIDENCIAS)
DATA_EVENTS = (EVENT_TIEMPOS, EVENT_INCIDENCIAS)


def canonical_json(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str)


def sha256_hex(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def _local_iso(dt: Optional[datetime]) -> Optional[str]:
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(MX).replace(microsecond=0).isoformat()


def _hhmm(t: Optional[time]) -> Optional[str]:
    return t.strftime("%H:%M") if t else None


# ------------------------------------------------------------------ incidencias (función pura)
def _inc(concepts: Dict[str, dict], codigo: str, cantidad: int, fecha: Optional[str], referencia: Optional[str] = None) -> Optional[dict]:
    c = concepts.get(codigo)
    if c is None or not c.get("activo", True) or cantidad <= 0:
        return None
    return {
        "concepto": codigo,
        "nombre": c["nombre"],
        "clave_externa": c.get("clave_externa"),
        "tipo": c["tipo"],
        "unidad": c["unidad"],
        "cantidad": int(cantidad),
        "fecha": fecha,
        "referencia": referencia,
    }


def incidencias_from_days(dias: Iterable[dict], concepts: Dict[str, dict]) -> List[dict]:
    """
    Convierte los días calculados de un trabajador en incidencias para nómina.
    Una falta se envía como día (no además como minutos) para no descontar dos veces.
    """
    out: List[dict] = []
    for d in dias:
        f = d["fecha"]
        st = d["estatus"]
        tipo = d.get("tipo_incidencia") or ""
        items: List[Optional[dict]] = []

        if st == "falta":
            items.append(_inc(concepts, "FALTA_INJUSTIFICADA", 1, f))
        elif st == "justificado":
            if tipo == "vacaciones":
                items.append(_inc(concepts, "VACACIONES", 1, f))
            elif tipo.startswith("incapacidad"):
                items.append(_inc(concepts, "INCAPACIDAD", 1, f, d.get("folio_imss")))
            elif d.get("con_goce_sueldo") is False:
                items.append(_inc(concepts, "PERMISO_SIN_GOCE", 1, f, tipo or None))
            elif "permiso" in tipo:
                items.append(_inc(concepts, "PERMISO_CON_GOCE", 1, f, tipo))
            else:
                items.append(_inc(concepts, "FALTA_JUSTIFICADA", 1, f, tipo or None))
        elif st in ("normal", "retardo", "incidencia"):
            items.append(_inc(concepts, "TIEMPO_NO_LABORADO", d.get("minutos_no_laborados", 0), f))
            items.append(_inc(concepts, "PERMISO_CON_GOCE_MINUTOS", d.get("minutos_permiso_con_goce", 0), f))
            if d.get("minutos_retardo", 0) > 0:
                items.append(_inc(concepts, "RETARDO", 1, f))
        elif st == "festivo_laborado":
            items.append(_inc(concepts, "FESTIVO_LABORADO", 1, f))
        elif st == "dia_libre" and d.get("minutos_laborados", 0) > 0 and tipo == "descanso_semanal":
            items.append(_inc(concepts, "DESCANSO_LABORADO", 1, f))

        if d.get("es_domingo") and d.get("minutos_laborados", 0) > 0:
            items.append(_inc(concepts, "PRIMA_DOMINICAL", 1, f))
        items.append(_inc(concepts, "HORAS_EXTRA_DOBLES", d.get("minutos_extra_dobles", 0), f))
        items.append(_inc(concepts, "HORAS_EXTRA_TRIPLES", d.get("minutos_extra_triples", 0), f))
        out.extend(i for i in items if i is not None)
    return out


def summarize_incidencias(incidencias: Iterable[dict]) -> List[dict]:
    tot: Dict[str, dict] = {}
    for i in incidencias:
        t = tot.setdefault(i["concepto"], {k: i[k] for k in ("concepto", "nombre", "clave_externa", "tipo", "unidad")} | {"cantidad": 0})
        t["cantidad"] += i["cantidad"]
    return sorted(tot.values(), key=lambda x: x["concepto"])


# ------------------------------------------------------------------ armado del documento
async def load_concepts(db: AsyncSession) -> Dict[str, dict]:
    from app.models.prenomina import PayrollConcept
    rows = (await db.execute(select(PayrollConcept).order_by(PayrollConcept.orden))).scalars().all()
    return {
        r.codigo: {"nombre": r.nombre, "tipo": r.tipo, "unidad": r.unidad, "clave_externa": r.clave_externa, "activo": r.activo}
        for r in rows
    }


def _date_range(a: date, b: date) -> List[date]:
    return [a + timedelta(days=i) for i in range((b - a).days + 1)]


async def build_period_payload(db: AsyncSession, period, version: int, week_start_dow: int,
                               generated_by: Optional[str] = None) -> dict:
    from app.models.attendance import AttendanceLog
    from app.models.shift import Shift
    from app.models.shift_day_schedule import ShiftDaySchedule
    from app.models.summary import AttendanceSummary
    from app.models.user import BiometricUser
    from app.services.schedule_resolver import resolve_shift_for_day

    concepts = await load_concepts(db)
    sums = (await db.execute(
        select(AttendanceSummary)
        .where(AttendanceSummary.fecha >= period.fecha_inicio, AttendanceSummary.fecha <= period.fecha_fin)
        .order_by(AttendanceSummary.employee_pin, AttendanceSummary.fecha)
    )).scalars().all()
    by_pin: Dict[str, List[Any]] = {}
    for s in sums:
        by_pin.setdefault(s.employee_pin, []).append(s)

    users = (await db.execute(select(BiometricUser).where(BiometricUser.pin.in_(list(by_pin) or [""])))).scalars().all()
    user_by_pin: Dict[str, Any] = {}
    for u in users:  # un PIN puede existir en varios relojes: se prefiere el registro activo
        if u.pin not in user_by_pin or (u.is_active and not user_by_pin[u.pin].is_active):
            user_by_pin[u.pin] = u

    shift_ids = {s.shift_id for s in sums if s.shift_id}
    shifts = {s.id: s for s in (await db.execute(select(Shift).where(Shift.id.in_(shift_ids or {None})))).scalars().all()} if shift_ids else {}
    day_rows: Dict[Any, list] = {}
    if shift_ids:
        for r in (await db.execute(select(ShiftDaySchedule).where(ShiftDaySchedule.shift_id.in_(shift_ids)))).scalars().all():
            day_rows.setdefault(r.shift_id, []).append(r)

    # Horarios de comida/descanso autorizados para un día concreto (sustituyen al del turno).
    from app.models.break_override import BreakScheduleOverride
    ovs = (await db.execute(select(BreakScheduleOverride).where(
        BreakScheduleOverride.fecha >= period.fecha_inicio, BreakScheduleOverride.fecha <= period.fecha_fin,
        BreakScheduleOverride.status == "aprobado"))).scalars().all()

    def pausa_programada(u, shift_id, fecha, tipo, view) -> Optional[dict]:
        tipos = ("comida",) if tipo == "comida" else ("descanso", "picnic")
        ov = next((o for o in ovs if o.fecha == fecha and o.tipo in tipos and u is not None and o.biometric_user_id == u.id), None) \
            or next((o for o in ovs if o.fecha == fecha and o.tipo in tipos and o.biometric_user_id is None
                     and o.shift_id == shift_id), None)
        minutos = int((view.minutos_comida if tipo == "comida" else view.minutos_descanso) or 0)
        ini = view.comida_inicio if tipo == "comida" else view.descanso_inicio
        fin = view.comida_fin if tipo == "comida" else view.descanso_fin
        if ov is not None:
            minutos = int(ov.minutos_autorizados or minutos)
            ini, fin = ov.hora_inicio_autorizada, ov.hora_fin_autorizada
        if not minutos:
            return None
        return {"inicio": _hhmm(ini), "fin": _hhmm(fin), "minutos": minutos, "autorizado_para_el_dia": ov is not None}

    start_utc = datetime.combine(period.fecha_inicio, time.min, tzinfo=MX)
    end_utc = datetime.combine(period.fecha_fin + timedelta(days=1), time.min, tzinfo=MX)
    logs = (await db.execute(
        select(AttendanceLog).where(
            AttendanceLog.pin.in_(list(by_pin) or [""]),
            AttendanceLog.punch_time >= start_utc,
            AttendanceLog.punch_time < end_utc,
        ).order_by(AttendanceLog.punch_time)
    )).scalars().all()
    punches: Dict[Tuple[str, date], List[dict]] = {}
    for lg in logs:
        local = lg.punch_time.astimezone(MX)
        punches.setdefault((lg.pin, local.date()), []).append({
            "checada_id": str(lg.id),
            "hora": local.replace(microsecond=0).isoformat(),
            "origen": "manual" if lg.is_manual else "dispositivo",
            "sentido": lg.status,
        })

    empleados = []
    for pin in sorted(by_pin):
        u = user_by_pin.get(pin)
        dias = []
        for s in by_pin[pin]:
            shift = shifts.get(s.shift_id)
            view = resolve_shift_for_day(shift, day_rows.get(s.shift_id, []), s.fecha.isoweekday()) if shift else None
            es_laboral = bool(view and s.fecha.isoweekday() in view.dias_laborales)
            st = s.status.value if hasattr(s.status, "value") else str(s.status)
            dias.append({
                "fecha": s.fecha.isoformat(),
                "dia_semana": s.fecha.isoweekday(),
                "estatus": st,
                "tipo_incidencia": s.tipo_incidencia,
                "turno": shift.nombre if shift else None,
                "horario_programado": {
                    "entrada": _hhmm(view.hora_entrada), "salida": _hhmm(view.hora_salida),
                    "tolerancia_minutos": view.tolerancia_minutos,
                    "comida": pausa_programada(u, s.shift_id, s.fecha, "comida", view),
                    "descanso": pausa_programada(u, s.shift_id, s.fecha, "descanso", view),
                } if es_laboral else None,
                "minutos_programados": int(s.minutos_programados or 0),
                "entrada": _local_iso(s.entrada),
                "salida": _local_iso(s.salida),
                "checadas": punches.get((pin, s.fecha), []),
                "minutos_laborados": int(s.minutos_laborados or 0),
                "minutos_comida": int(s.minutos_comida or 0),
                "minutos_retardo": int(s.retardo_minutos or 0),
                "minutos_salida_anticipada": int(s.minutos_salida_anticipada or 0),
                "minutos_no_laborados": int(s.minutos_no_laborados or 0),
                "minutos_permiso_con_goce": int(s.minutos_permiso_con_goce or 0),
                "minutos_extra_autorizados": int(s.minutos_extra_autorizados or 0),
                "minutos_extra_dobles": int(s.minutos_extra_dobles or 0),
                "minutos_extra_triples": int(s.minutos_extra_triples or 0),
                "es_festivo": bool(s.es_festivo),
                "es_domingo": s.fecha.isoweekday() == 7,
                "folio_imss": s.numero_incapacidad_imss,
                "con_goce_sueldo": s.con_goce_sueldo,
                "notas": s.notes,
                "alertas_legales": list(s.alertas_legales or []),
                "pausas": list(s.pausas or []),
            })
        incidencias = incidencias_from_days(dias, concepts)
        nombre = u.nombre_completo if u is not None else None
        empleados.append({
            "pin": pin,
            "numero_trabajador": u.numero_trabajador if u else None,
            "nombre": nombre,
            "rfc": u.rfc if u else None,
            "curp": u.curp if u else None,
            "nss": u.nss_imss if u else None,
            "puesto": u.puesto if u else None,
            "dias": dias,
            "totales": {
                "minutos_programados": sum(d["minutos_programados"] for d in dias),
                "minutos_laborados": sum(d["minutos_laborados"] for d in dias),
                "minutos_no_laborados": sum(d["minutos_no_laborados"] for d in dias if d["estatus"] in ("normal", "retardo", "incidencia")),
                "minutos_permiso_con_goce": sum(d["minutos_permiso_con_goce"] for d in dias),
                "minutos_extra_dobles": sum(d["minutos_extra_dobles"] for d in dias),
                "minutos_extra_triples": sum(d["minutos_extra_triples"] for d in dias),
                "faltas": sum(1 for d in dias if d["estatus"] == "falta"),
                "retardos": sum(1 for d in dias if d["minutos_retardo"] > 0),
            },
            "incidencias": incidencias,
            "resumen_incidencias": summarize_incidencias(incidencias),
        })

    semanas = []
    ws = ll.week_start_for(period.fecha_inicio, week_start_dow)
    while ws <= period.fecha_fin:
        semanas.append(ll.limits_for_week(ws).as_dict())
        ws += timedelta(days=7)

    return {
        "esquema": SCHEMA,
        "periodo": {
            "id": str(period.id),
            "nombre": period.nombre,
            "tipo": period.tipo,
            "fecha_inicio": period.fecha_inicio.isoformat(),
            "fecha_fin": period.fecha_fin.isoformat(),
            "version": version,
            "dia_inicio_semana": week_start_dow,
        },
        "generado_por": generated_by,
        "reglas": {
            "unidad_tiempo": "minutos",
            "tolerancia": "Dentro de la tolerancia no hay descuento; fuera de tolerancia se descuenta todo el retraso desde la hora de entrada. Comparación a minuto de reloj.",
            "tiempo_no_laborado": "retardo fuera de tolerancia + salida anticipada - reposición autorizada",
            "horas_extra": "Clasificación semanal Art. 66/68 LFT (reforma DOF 01-05-2026)",
        },
        "limites_legales": semanas,
        "conceptos": concepts,
        "empleados": empleados,
    }


def event_bodies(payload: dict, payload_hash: str, previous_version: Optional[int]) -> Dict[str, dict]:
    """Cuerpos de los webhooks de una versión. Todos referencian la versión y hash del documento completo.
    `periodo.estado` dice si la versión es la publicada (para revisión y firma) o la final (cerrada)."""
    meta = {
        "esquema": payload["esquema"],
        "periodo_id": payload["periodo"]["id"],
        "version": payload["periodo"]["version"],
        "periodo": payload["periodo"],
        "documento_sha256": payload_hash,
        "reemplaza_version": previous_version,
    }
    tiempos = {
        **meta,
        "evento": EVENT_TIEMPOS,
        "reglas": payload["reglas"],
        "limites_legales": payload["limites_legales"],
        "empleados": [
            {k: e[k] for k in ("pin", "numero_trabajador", "nombre", "rfc", "curp", "nss", "dias", "totales")}
            for e in payload["empleados"]
        ],
    }
    incidencias = {
        **meta,
        "evento": EVENT_INCIDENCIAS,
        "conceptos": payload["conceptos"],
        "empleados": [
            {k: e[k] for k in ("pin", "numero_trabajador", "nombre", "rfc", "curp", "nss", "incidencias", "resumen_incidencias")}
            for e in payload["empleados"]
        ],
    }
    return {EVENT_TIEMPOS: tiempos, EVENT_INCIDENCIAS: incidencias}


def data_fingerprint(payload: dict) -> str:
    """Huella de lo que importa a la nómina (sin versión, estado ni quién lo generó): si no cambió
    desde la versión publicada, el cierre no necesita una versión nueva."""
    return sha256_hex(canonical_json({k: payload.get(k) for k in ("empleados", "conceptos", "limites_legales", "reglas")}))


async def blocking_issues(db: AsyncSession, period) -> List[dict]:
    """Motivos que impiden cerrar el periodo."""
    from app.models.adjustment import AttendanceAdjustment
    from app.models.overtime import OvertimeAuthorization
    from app.models.summary import AttendanceSummary, SummaryStatus

    issues: List[dict] = []
    pend = (await db.execute(select(AttendanceSummary.employee_pin, AttendanceSummary.fecha).where(
        AttendanceSummary.fecha >= period.fecha_inicio, AttendanceSummary.fecha <= period.fecha_fin,
        AttendanceSummary.status == SummaryStatus.PENDIENTE_REVISION,
    ))).all()
    for pin, f in pend:
        issues.append({"codigo": "JORNADA_PENDIENTE", "pin": pin, "fecha": f.isoformat(),
                       "mensaje": "Jornada incompleta (falta checada de salida): registre un ajuste."})

    start = datetime.combine(period.fecha_inicio, time.min, tzinfo=MX)
    end = datetime.combine(period.fecha_fin + timedelta(days=1), time.min, tzinfo=MX)
    adjs = (await db.execute(select(AttendanceAdjustment).where(
        AttendanceAdjustment.status == "pendiente",
        AttendanceAdjustment.fecha_hora_ajuste >= start, AttendanceAdjustment.fecha_hora_ajuste < end,
    ))).scalars().all()
    for a in adjs:
        issues.append({"codigo": "AJUSTE_PENDIENTE", "pin": a.pin, "fecha": a.fecha_hora_ajuste.astimezone(MX).date().isoformat(),
                       "mensaje": "Solicitud de ajuste sin resolver (apruebe o rechace)."})

    ots = (await db.execute(select(OvertimeAuthorization).where(
        OvertimeAuthorization.status == "pendiente",
        OvertimeAuthorization.fecha >= period.fecha_inicio, OvertimeAuthorization.fecha <= period.fecha_fin,
    ))).scalars().all()
    for o in ots:
        issues.append({"codigo": "TIEMPO_EXTRA_PENDIENTE", "pin": None, "biometric_user_id": str(o.biometric_user_id),
                       "fecha": o.fecha.isoformat(), "mensaje": "Tiempo extra detectado sin autorizar ni rechazar."})
    issues.extend(await invalid_clock_punches(db, start, end))
    return issues


# Una checada con fecha anterior a esto o más de 1 día en el futuro solo puede venir de un reloj con
# la hora mal (pila interna agotada: el SilkFP-100TA vuelve a 1970 en cada reinicio).
MIN_VALID_PUNCH = datetime(2020, 1, 1, tzinfo=MX)
MAX_FUTURE_SKEW = timedelta(days=1)


async def invalid_clock_punches(db: AsyncSession, start: datetime, end: datetime) -> List[dict]:
    """
    Checadas RECIBIDAS en el periodo cuya fecha del reloj es imposible. No se modifican (registro
    inmutable): quedan fuera del cálculo, así que ese día saldría como falta. Se exige un ajuste
    del trabajador para ese día (aprobado o rechazado) antes de cerrar.
    """
    from app.models.adjustment import AttendanceAdjustment
    from app.models.attendance import AttendanceLog
    from app.models.device import Device

    rows = (await db.execute(
        select(AttendanceLog, Device.alias).join(Device, Device.id == AttendanceLog.device_id, isouter=True).where(
            AttendanceLog.created_at >= start, AttendanceLog.created_at < end,
            (AttendanceLog.punch_time < MIN_VALID_PUNCH) | (AttendanceLog.punch_time > AttendanceLog.created_at + MAX_FUTURE_SKEW),
        ).order_by(AttendanceLog.created_at)
    )).all()
    out: List[dict] = []
    for log, alias in rows:
        recibida = log.created_at.astimezone(MX)
        dia_ini = datetime.combine(recibida.date(), time.min, tzinfo=MX)
        resuelto = (await db.execute(select(AttendanceAdjustment.id).where(
            AttendanceAdjustment.pin == log.pin, AttendanceAdjustment.status != "pendiente",
            AttendanceAdjustment.fecha_hora_ajuste >= dia_ini,
            AttendanceAdjustment.fecha_hora_ajuste < dia_ini + timedelta(days=1),
        ).limit(1))).first()
        if resuelto:
            continue
        out.append({
            "codigo": "CHECADA_FECHA_INVALIDA", "pin": log.pin, "fecha": recibida.date().isoformat(),
            "mensaje": (f"El reloj {alias or ''} registró una checada con fecha {log.punch_time.astimezone(MX):%Y-%m-%d %H:%M} "
                        f"(hora del reloj incorrecta). Se recibió el {recibida:%Y-%m-%d a las %H:%M}: registre un ajuste "
                        f"con la hora real y revise la hora del reloj."),
        })
    return out


async def period_warnings(db: AsyncSession, period) -> List[dict]:
    """Avisos que NO impiden cerrar pero conviene revisar antes de enviar a nómina."""
    from app.models.shift import UserShift
    from app.models.user import BiometricUser

    users = (await db.execute(select(BiometricUser).where(BiometricUser.is_active.is_(True)))).scalars().all()
    assigned = set((await db.execute(select(UserShift.biometric_user_id).where(
        UserShift.start_date <= period.fecha_fin,
        (UserShift.end_date.is_(None) | (UserShift.end_date >= period.fecha_inicio)),
    ))).scalars().all())
    out = []
    for u in users:
        if u.id not in assigned:
            out.append({"codigo": "SIN_TURNO_ASIGNADO", "pin": u.pin, "fecha": None,
                        "mensaje": "Sin turno propio en el periodo: se calcula con el turno general de la empresa "
                                   "(sus días sin checadas cuentan como falta)."})
    return out
