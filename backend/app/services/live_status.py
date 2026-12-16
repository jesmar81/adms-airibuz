"""
Estado de asistencia EN VIVO del día: quién no ha llegado, quién está en pausa, quién no ha regresado
de su comida/descanso a tiempo y quién regresó tarde. Usa exactamente las mismas reglas que el
cálculo diario (horario por día, tolerancia, ajustes aprobados y clasificación de checadas).
"""
from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import List, Optional

from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import labor_law
from app.core.config import settings
from app.models.adjustment import AttendanceAdjustment
from app.models.break_override import BreakScheduleOverride
from app.models.holiday import Holiday
from app.models.incident import EmployeeIncident
from app.models.user import BiometricUser
from app.schemas.attendance import STATUS_LABELS
from app.services.attendance_calculation import (
    jornada_programada, mx_tz, pausas_del_dia, pausas_programadas, sanitize_consecutive_punches,
)
from app.services.punch_classifier import classify, sin_regreso
from app.workers.tasks.summary_calculator import load_day_punches, resolve_user_shift

# Orden de gravedad para la lista
_ORDEN = {"no_ha_llegado": 0, "no_ha_regresado": 1, "checada_faltante": 2, "sin_salida": 3, "no_se_presento": 4,
          "regreso_tarde": 5, "retardo": 6, "en_pausa": 7, "trabajando": 8, "por_llegar": 9, "salio": 10}
MARGEN_SALIDA = timedelta(minutes=60)  # después de esto sin checar salida: "sin checada de salida"


def _hm(dt: Optional[datetime]) -> Optional[str]:
    return dt.astimezone(mx_tz).strftime("%H:%M") if dt else None


def _mins(a: datetime, b: datetime) -> int:
    return int((labor_law.truncate_to_minute(b) - labor_law.truncate_to_minute(a)).total_seconds() // 60)


async def live_status(db: AsyncSession, ahora: Optional[datetime] = None) -> dict:
    ahora = (ahora or datetime.now(mx_tz)).astimezone(mx_tz)
    hoy = ahora.date()
    holiday = (await db.execute(select(Holiday).where(Holiday.fecha == hoy))).scalar_one_or_none()
    users = (await db.execute(select(BiometricUser).where(BiometricUser.is_active.is_(True)))).scalars().all()
    debounce = getattr(settings, "ATTENDANCE_DEBOUNCE_SECONDS", 60)

    filas: List[dict] = []
    justificados = 0
    vistos = set()
    for u in users:
        if u.pin in vistos:  # misma persona dada de alta en varios relojes
            continue
        vistos.add(u.pin)
        fecha, shift_model, view = await _jornada_vigente(db, u, hoy, ahora)
        if view is None or fecha.isoweekday() not in (view.dias_laborales or []) or (holiday and fecha == hoy):
            continue
        incidencia = (await db.execute(select(EmployeeIncident.id).where(
            EmployeeIncident.biometric_user_id == u.id, EmployeeIncident.status == "aprobado",
            EmployeeIncident.fecha_inicio <= fecha, EmployeeIncident.fecha_fin >= fecha,
        ).limit(1))).first()
        if incidencia:
            justificados += 1
            continue
        filas.append(await _estado_trabajador(db, u, fecha, view, ahora, debounce))

    filas.sort(key=lambda f: (_ORDEN.get(f["estado"], 9), f["nombre"] or ""))
    cuenta = lambda *estados: sum(1 for f in filas if f["estado"] in estados)
    return {
        "ahora": ahora.isoformat(),
        "fecha": hoy.isoformat(),
        "festivo": holiday.nombre if holiday else None,
        "resumen": {
            "esperados": len(filas),
            "presentes": cuenta("trabajando", "en_pausa", "no_ha_regresado", "regreso_tarde", "retardo", "checada_faltante", "sin_salida"),
            "no_han_llegado": cuenta("no_ha_llegado"),
            "no_se_presentaron": cuenta("no_se_presento"),
            "sin_salida": cuenta("sin_salida"),
            "por_llegar": cuenta("por_llegar"),
            "en_pausa": cuenta("en_pausa"),
            "no_han_regresado": cuenta("no_ha_regresado"),
            "regresaron_tarde": sum(1 for f in filas if any(p["exceso"] for p in f["pausas"])),
            "retardos": sum(1 for f in filas if f["minutos_retardo"]),
            "checadas_faltantes": sum(1 for f in filas if f["faltantes"]),
            "salieron": cuenta("salio"),
            "justificados": justificados,
        },
        "trabajadores": filas,
    }


async def _jornada_vigente(db, u, hoy: date, ahora: datetime):
    """Turno nocturno de ayer que sigue en curso (cruza medianoche) o el turno de hoy."""
    ayer = hoy - timedelta(days=1)
    shift_y, view_y = await resolve_user_shift(db, u, ayer)
    if view_y is not None and ayer.isoweekday() in (view_y.dias_laborales or []):
        e, s, cruza = jornada_programada(ayer, view_y)
        if cruza and ahora < s + timedelta(hours=1):
            return ayer, shift_y, view_y
    shift, view = await resolve_user_shift(db, u, hoy)
    return hoy, shift, view


async def _estado_trabajador(db, u, fecha: date, view, ahora: datetime, debounce: int) -> dict:
    prog_e, prog_s, _ = jornada_programada(fecha, view)
    overrides = (await db.execute(select(BreakScheduleOverride).where(
        BreakScheduleOverride.fecha == fecha, BreakScheduleOverride.status == "aprobado",
        or_(BreakScheduleOverride.biometric_user_id == u.id,
            and_(BreakScheduleOverride.biometric_user_id.is_(None), BreakScheduleOverride.shift_id == view.id)),
    ))).scalars().all()
    del_dia = pausas_del_dia(fecha, view, overrides)
    raw, _, _ = await load_day_punches(db, u.pin, fecha, view)
    punches = sanitize_consecutive_punches(raw, debounce_seconds=debounce)
    c = classify(punches, prog_e, prog_s, pausas_programadas(del_dia), ahora=ahora)

    tolerancia = int(view.tolerancia_minutos or 0)
    retardo = 0
    if c.entrada is not None:
        _, retardo = labor_law.late_minutes(prog_e, c.entrada.punch_time.astimezone(mx_tz), tolerancia)

    pausas = []
    pausa_abierta = None
    for pr in c.pausas:
        if pr.salida is None and pr.regreso is None:
            continue
        d = {"tipo": pr.nombre, "salida": _hm(pr.salida.punch_time if pr.salida else None),
             "regreso": _hm(pr.regreso.punch_time if pr.regreso else None),
             "permitidos": pr.minutos_permitidos, "minutos": pr.minutos, "exceso": pr.exceso}
        if pr.salida is not None and pr.regreso is None and c.salida is None:
            fuera = _mins(pr.salida.punch_time, ahora)
            limite = pr.salida.punch_time + timedelta(minutes=pr.minutos_permitidos)
            d.update(minutos=fuera, exceso=max(0, fuera - pr.minutos_permitidos), debe_regresar=_hm(limite))
            pausa_abierta = d
        pausas.append(d)

    # Su última checada fue salir a una pausa y no volvió (aunque ya pasó la hora de salida): sigue
    # "no ha regresado" hasta que alguien confirme "Terminar jornada" o registre el regreso.
    abierta = sin_regreso(c, pausas_programadas(del_dia), prog_s)
    if abierta is not None and pausa_abierta is None:
        nombre, ps_ = abierta
        permitidos = next((p.minutos for p in del_dia if p.nombre == nombre), 0)
        fuera = _mins(ps_.punch_time, ahora)
        pausa_abierta = {"tipo": nombre, "salida": _hm(ps_.punch_time), "regreso": None, "permitidos": permitidos,
                         "minutos": fuera, "exceso": max(0, fuera - permitidos),
                         "debe_regresar": _hm(ps_.punch_time + timedelta(minutes=permitidos))}
        if not any(x["tipo"] == nombre for x in pausas):
            pausas.append(pausa_abierta)
    if pausa_abierta is not None:
        pend = (await db.execute(select(AttendanceAdjustment.id).where(
            AttendanceAdjustment.pin == u.pin, AttendanceAdjustment.status == "pendiente",
            AttendanceAdjustment.tipo_ajuste == "editar", AttendanceAdjustment.sentido == 1,
            AttendanceAdjustment.attendance_log_id.in_([p.id for p in punches if getattr(p, "id", None)]),
        ))).first()
        pausa_abierta["fin_jornada_por_aprobar"] = pend is not None

    faltantes = [f for f in c.faltantes if f not in ("entrada", "salida")
                 and not (pausa_abierta and f == f"{pausa_abierta['tipo']}:regreso")]
    if c.entrada is None and not punches:
        if ahora > prog_s:
            estado = "no_se_presento"
        else:
            estado = "no_ha_llegado" if ahora > prog_e + timedelta(minutes=tolerancia) else "por_llegar"
    elif pausa_abierta is not None:
        estado = "no_ha_regresado" if pausa_abierta["exceso"] > 0 else "en_pausa"
    elif c.salida is not None:
        estado = "salio"
    elif faltantes or c.entrada is None:
        estado = "checada_faltante"
    elif ahora > prog_s + MARGEN_SALIDA:
        estado = "sin_salida"
    elif any(p["exceso"] for p in pausas):
        estado = "regreso_tarde"
    elif retardo:
        estado = "retardo"
    else:
        estado = "trabajando"

    return {
        "biometric_user_id": str(u.id),
        "pin": u.pin,
        "nombre": u.nombre_completo,
        "fecha": fecha.isoformat(),
        "estado": estado,
        "entrada_programada": _hm(prog_e),
        "salida_programada": _hm(prog_s),
        "tolerancia_minutos": tolerancia,
        "entrada": _hm(c.entrada.punch_time if c.entrada else None),
        "salida": _hm(c.salida.punch_time if c.salida else None),
        "minutos_retardo": retardo,
        "minutos_sin_llegar": max(0, _mins(prog_e, ahora)) if estado == "no_ha_llegado" else 0,
        "pausa_actual": pausa_abierta,
        "pausas": pausas,
        "faltantes": faltantes + (["entrada"] if c.entrada is None and punches else []),
        "checadas": [
            {"id": str(p.id) if getattr(p, "id", None) else None, "hora": _hm(p.punch_time),
             "tipo": c.tipos.get(id(p)), "tipo_nombre": STATUS_LABELS.get(c.tipos.get(id(p)), "Ignorada (repetida)"),
             "definida": bool(getattr(p, "is_manual", False)), "ignorada": p in c.ignoradas}
            for p in punches
        ],
    }
