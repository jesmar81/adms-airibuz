"""
Periodos SEMANALES de pre-nómina: alta, consulta consolidada (en minutos), publicación (revisión y
firma del trabajador), cierre con versión inmutable + webhooks a nómina, reapertura controlada y baja
de periodos nunca publicados. El flujo completo está en app/services/payroll_workflow.py.
"""
import uuid
from datetime import date, datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_db, require_permission
from app.models.payroll_period import PayrollPeriod
from app.schemas.auth import UserProfile
from app.schemas.payroll_period import (
    PayrollEmployeeConsolidated,
    PayrollPeriodDetailResponse,
    PayrollPeriodResponse,
)
from app.core.hoy import hoy_mx

router = APIRouter(prefix="/payroll-periods", tags=["Periodos de Nómina"])


def consolidate_from_payload(payload: dict) -> tuple[List[PayrollEmployeeConsolidated], Dict[str, Any]]:
    """
    Resumen por trabajador derivado del MISMO documento de pre-nómina que se envía a nómina
    (prenomina.build_period_payload), para que pantalla y webhook nunca difieran.
    """
    employees: List[PayrollEmployeeConsolidated] = []
    for e in payload["empleados"]:
        t = e["totales"]
        c = PayrollEmployeeConsolidated(
            pin=e["pin"], numero_trabajador=e.get("numero_trabajador"), employee_name=e.get("nombre") or f"PIN {e['pin']}",
            rfc=e.get("rfc"), curp=e.get("curp"), nss_imss=e.get("nss"),
            minutos_programados=t["minutos_programados"], minutos_laborados=t["minutos_laborados"],
            minutos_no_laborados=t["minutos_no_laborados"], minutos_extra_dobles=t["minutos_extra_dobles"],
            minutos_extra_triples=t["minutos_extra_triples"], faltas=t["faltas"], retardos=t["retardos"],
        )
        for d in e["dias"]:
            st, tipo = d["estatus"], d.get("tipo_incidencia") or ""
            if st in ("normal", "retardo", "incidencia", "festivo_laborado") and d.get("entrada"):
                c.dias_trabajados += 1
            if st == "dia_libre":
                c.dias_descanso += 1
            elif st == "festivo":
                c.dias_festivos += 1
            elif st == "festivo_laborado":
                c.dias_festivos_laborados += 1
            elif st == "pendiente_revision":
                c.jornadas_pendientes += 1
            elif st == "justificado":
                if tipo == "vacaciones":
                    c.vacaciones += 1
                elif tipo.startswith("incapacidad"):
                    c.incapacidades += 1
                elif "permiso" in tipo:
                    c.permisos += 1
                else:
                    c.faltas_justificadas += 1
            c.minutos_retardo += d["minutos_retardo"]
            c.minutos_salida_anticipada += d["minutos_salida_anticipada"]
        employees.append(c)

    campos = ("minutos_laborados", "minutos_no_laborados", "minutos_extra_dobles", "minutos_extra_triples", "faltas",
              "retardos", "incapacidades", "vacaciones", "faltas_justificadas", "permisos", "jornadas_pendientes")
    totales: Dict[str, Any] = {"total_colaboradores": len(employees)}
    totales.update({k: sum(getattr(e, k) for e in employees) for k in campos})
    return employees, totales


async def _validate_new_period(db: AsyncSession, tipo: str, fecha_inicio, fecha_fin) -> None:
    """Periodos semanales alineados al día de inicio configurado, de 7 días exactos y sin traslapes."""
    from datetime import timedelta
    from app.services.app_settings import get_week_start
    from app.core.labor_law import DIAS_NOMBRE

    if tipo == "semanal":
        dow = await get_week_start(db)
        if fecha_inicio.isoweekday() != dow:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"La semana de nómina inicia en {DIAS_NOMBRE[dow]}; {fecha_inicio.isoformat()} es {DIAS_NOMBRE[fecha_inicio.isoweekday()]}.",
            )
        if fecha_fin != fecha_inicio + timedelta(days=6):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Un periodo semanal debe terminar el {(fecha_inicio + timedelta(days=6)).isoformat()} (7 días).",
            )
    res = await db.execute(
        select(PayrollPeriod).where(PayrollPeriod.fecha_inicio <= fecha_fin, PayrollPeriod.fecha_fin >= fecha_inicio)
    )
    overlap = res.scalars().first()
    if isinstance(overlap, PayrollPeriod):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"El periodo se traslapa con '{overlap.nombre}' ({overlap.fecha_inicio} a {overlap.fecha_fin}).",
        )


@router.post("/semana", response_model=PayrollPeriodResponse, status_code=status.HTTP_201_CREATED)
async def create_weekly_period(
    fecha: Optional[date] = None,
    db: AsyncSession = Depends(get_db),
    current_user: UserProfile = Depends(require_permission("payroll", "create")),
):
    """Crea el periodo semanal que contiene `fecha` (por defecto hoy), alineado al día de inicio configurado."""
    from datetime import timedelta
    from app.core.labor_law import week_start_for
    from app.services.app_settings import get_week_start

    f = fecha or hoy_mx()
    ini = week_start_for(f, await get_week_start(db))
    fin = ini + timedelta(days=6)
    await _validate_new_period(db, "semanal", ini, fin)
    period = PayrollPeriod(
        id=uuid.uuid4(), nombre=f"Semana {ini.isoformat()} al {fin.isoformat()}", tipo="semanal",
        fecha_inicio=ini, fecha_fin=fin, status="abierto", version=0,
    )
    db.add(period)
    await db.commit()
    await db.refresh(period)
    return period


@router.get("", response_model=List[PayrollPeriodResponse])
async def list_payroll_periods(
    anio: Optional[int] = Query(None, ge=2000, le=2100, description="Año de inicio del periodo; por omisión el año en curso"),
    db: AsyncSession = Depends(get_db),
    current_user: UserProfile = Depends(get_current_user),
):
    """Periodos de UN año (por omisión el actual). Usa el índice de fecha_inicio: no crece con los años."""
    anio = anio or hoy_mx().year
    stmt = (select(PayrollPeriod)
            .where(PayrollPeriod.fecha_inicio >= date(anio, 1, 1), PayrollPeriod.fecha_inicio < date(anio + 1, 1, 1))
            .order_by(PayrollPeriod.fecha_inicio.desc()))
    return (await db.execute(stmt)).scalars().all()


@router.get("/anios")
async def list_payroll_period_years(
    db: AsyncSession = Depends(get_db),
    current_user: UserProfile = Depends(get_current_user),
):
    """Años que tienen periodos, con cuántos hay y cuántos siguen sin cerrar."""
    anio = func.extract("year", PayrollPeriod.fecha_inicio)
    rows = (await db.execute(
        select(anio.label("anio"), func.count().label("total"),
               func.count().filter(PayrollPeriod.status.in_(("abierto", "publicado"))).label("sin_cerrar"))
        .group_by(anio).order_by(anio.desc())
    )).all()
    actual = hoy_mx().year
    out = [{"anio": int(r.anio), "total": r.total, "sin_cerrar": r.sin_cerrar} for r in rows]
    if not any(r["anio"] == actual for r in out):
        out.insert(0, {"anio": actual, "total": 0, "sin_cerrar": 0})
    return out


@router.get("/por-fecha", response_model=Optional[PayrollPeriodResponse])
async def payroll_period_for_date(
    fecha: date = Query(..., description="Cualquier día; devuelve el periodo que lo contiene"),
    db: AsyncSession = Depends(get_db),
    current_user: UserProfile = Depends(get_current_user),
):
    """Ir directo a la semana de una fecha, de cualquier año."""
    return (await db.execute(
        select(PayrollPeriod).where(PayrollPeriod.fecha_inicio <= fecha, PayrollPeriod.fecha_fin >= fecha)
        .order_by(PayrollPeriod.fecha_inicio.desc()).limit(1)
    )).scalars().first()


@router.get("/{period_id}", response_model=PayrollPeriodDetailResponse)
async def get_payroll_period_detail(
    period_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: UserProfile = Depends(get_current_user),
):
    """Resumen de la semana por trabajador (mismos números que el documento enviado a nómina)."""
    period = await db.get(PayrollPeriod, period_id)
    if not period:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Periodo no encontrado.")

    from app.services.app_settings import get_week_start
    from app.services.prenomina import build_period_payload

    payload = await build_period_payload(db, period, period.version or 0, await get_week_start(db))
    employees, totales = consolidate_from_payload(payload)

    return PayrollPeriodDetailResponse(
        period=PayrollPeriodResponse.model_validate(period),
        employees=employees,
        totales=totales,
    )


def _flujo_http(e) -> HTTPException:
    if e.detalle:
        return HTTPException(status_code=e.status_code, detail={"mensaje": e.mensaje, "pendientes": e.detalle})
    return HTTPException(status_code=e.status_code, detail=e.mensaje)


@router.put("/{period_id}/publicar", response_model=PayrollPeriodResponse)
async def publish_payroll_period(
    period_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: UserProfile = Depends(require_permission("payroll", "update")),
):
    """
    Publica la semana terminada: congela una versión inmutable, envía `prenomina.tiempos` y
    `prenomina.incidencias` para que el trabajador la vea (la nómina no la toma hasta el cierre),
    genera los acuses para firma y abre el plazo de reclamaciones. Con la semana ya publicada, publica
    una versión corregida (reemplaza a la anterior). Bloquea si hay pendientes sin resolver.
    """
    from app.services.payroll_workflow import FlujoError, publicar

    period = await db.get(PayrollPeriod, period_id)
    if not period:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Periodo no encontrado.")
    try:
        return await publicar(db, period, current_user.full_name or current_user.username)
    except FlujoError as e:
        raise _flujo_http(e)


@router.put("/{period_id}/close", response_model=PayrollPeriodResponse)
async def close_payroll_period(
    period_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: UserProfile = Depends(require_permission("payroll", "update")),
):
    """
    Cierre definitivo de una semana publicada (normalmente lo hace solo el sistema al vencer el plazo).
    Solo después del plazo de reclamaciones y sin reclamaciones pendientes. Si hubo cambios sin publicar,
    envía primero la versión final; después `prenomina.cierre`, con el que la nómina ya puede tomarla.
    """
    from app.services.payroll_workflow import FlujoError, cerrar

    period = await db.get(PayrollPeriod, period_id)
    if not period:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Periodo no encontrado.")
    try:
        return await cerrar(db, period, current_user.full_name or current_user.username)
    except FlujoError as e:
        raise _flujo_http(e)


class PlazoPayload(BaseModel):
    hasta: date = Field(..., description="Último día (inclusive) para reclamar")
    motivo: str = Field(..., min_length=10, max_length=1000)


@router.put("/{period_id}/plazo", response_model=PayrollPeriodResponse)
async def extend_claim_window(
    period_id: uuid.UUID,
    payload: PlazoPayload,
    db: AsyncSession = Depends(get_db),
    current_user: UserProfile = Depends(get_current_user),
):
    """Extiende el plazo de reclamaciones de una semana publicada (solo administrador, con motivo)."""
    from app.services.payroll_workflow import FlujoError, extender_plazo

    if current_user.role not in ("admin", "superadmin") and not getattr(current_user, "is_superadmin", False):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Solo un administrador extiende el plazo.")
    period = await db.get(PayrollPeriod, period_id)
    if not period:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Periodo no encontrado.")
    try:
        return await extender_plazo(db, period, payload.hasta, payload.motivo, current_user.full_name or current_user.username)
    except FlujoError as e:
        raise _flujo_http(e)


class ReopenPayload(BaseModel):
    motivo: str = Field(..., min_length=10, max_length=1000)


@router.put("/{period_id}/reopen", response_model=PayrollPeriodResponse)
async def reopen_payroll_period(
    period_id: uuid.UUID,
    payload: ReopenPayload,
    db: AsyncSession = Depends(get_db),
    current_user: UserProfile = Depends(get_current_user),
):
    """
    Reabre un periodo cerrado para una corrección extraordinaria. Requiere rol admin y motivo.
    La versión enviada se conserva intacta; al volver a cerrar se genera la versión siguiente
    y el sistema de nómina la recibe con `reemplaza_version`.
    """
    if current_user.role not in ("admin", "superadmin") and not getattr(current_user, "is_superadmin", False):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Solo un administrador puede reabrir un periodo.")
    period = await db.get(PayrollPeriod, period_id)
    if not period:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Periodo no encontrado.")
    if period.status == "abierto":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="El periodo ya está abierto.")

    period.status = "abierto"
    period.cerrado_por = None
    period.cerrado_at = None
    period.cierre_programado = None
    period.cierre_bloqueo = None
    period.motivo_reapertura = payload.motivo.strip()
    period.reabierto_por = current_user.full_name or current_user.username
    period.reabierto_at = datetime.now(timezone.utc)

    await db.commit()
    await db.refresh(period)
    return period


@router.delete("/{period_id}")
async def delete_payroll_period(
    period_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: UserProfile = Depends(get_current_user),
):
    """Elimina un periodo que NUNCA se ha cerrado. Un periodo con versiones cerradas no se borra."""
    period = await db.get(PayrollPeriod, period_id)
    if not period:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Periodo no encontrado.")
    if (period.version or 0) > 0 or period.status != "abierto":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="El periodo ya tuvo versiones cerradas/enviadas y forma parte del registro; no puede eliminarse.",
        )

    await db.delete(period)
    await db.commit()
    return {"success": True, "message": "Periodo eliminado exitosamente."}
