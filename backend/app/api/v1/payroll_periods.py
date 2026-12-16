"""
Periodos SEMANALES de pre-nómina: alta, consulta consolidada (en minutos), cierre con versión
inmutable + webhooks a nómina, reapertura controlada y baja de periodos nunca cerrados.
"""
import uuid
from datetime import date, datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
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
    db: AsyncSession = Depends(get_db),
    current_user: UserProfile = Depends(get_current_user),
):
    """Lista todos los periodos de nómina registrados."""
    stmt = select(PayrollPeriod).order_by(PayrollPeriod.fecha_inicio.desc())
    res = await db.execute(stmt)
    return res.scalars().all()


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


@router.put("/{period_id}/close", response_model=PayrollPeriodResponse)
async def close_payroll_period(
    period_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: UserProfile = Depends(get_current_user),
):
    """
    Cierra el periodo y congela una VERSIÓN inmutable de la pre-nómina:
      1. Recalcula todos los días del periodo.
      2. Bloquea el cierre si hay jornadas pendientes, ajustes o tiempo extra sin resolver.
      3. Guarda el documento canónico con su SHA-256 (no puede modificarse ni borrarse).
      4. Genera los acuses a imprimir por trabajador y las entregas de webhook al sistema de nómina.
      5. Solicita un sello de tiempo RFC 3161 de la bitácora.
    """
    from datetime import timedelta
    from app.models.prenomina import PayrollPeriodSnapshot
    from app.services.app_settings import get_week_start
    from app.services.prenomina import blocking_issues, build_period_payload, canonical_json, sha256_hex
    from app.services.acknowledgments import create_acknowledgments
    from app.services.webhooks import create_deliveries
    from app.workers import dispatch
    from app.workers.tasks import summary_calculator

    period = await db.get(PayrollPeriod, period_id)
    if not period:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Periodo no encontrado.")
    if period.status != "abierto":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"El periodo ya está '{period.status}'.")

    # 1. Recalcular todo el periodo con las reglas vigentes
    f = period.fecha_inicio
    while f <= period.fecha_fin:
        await summary_calculator.calculate_daily_summary_async(f)
        f += timedelta(days=1)
    db.expire_all()
    await db.refresh(period)

    # 2. Bloqueos
    issues = await blocking_issues(db, period)
    if issues:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"mensaje": f"No se puede cerrar: {len(issues)} pendiente(s) por resolver.", "pendientes": issues},
        )

    # 3. Versión inmutable
    actor = current_user.full_name or current_user.username
    version = (period.version or 0) + 1
    payload = await build_period_payload(db, period, version, await get_week_start(db), actor)
    documento = canonical_json(payload)
    snapshot = PayrollPeriodSnapshot(
        id=uuid.uuid4(), period_id=period.id, version=version, payload=documento,
        payload_hash=sha256_hex(documento), empleados=len(payload["empleados"]), created_by=actor,
    )
    db.add(snapshot)
    period.version = version
    period.status = "cerrado"
    period.cerrado_por = actor
    period.cerrado_at = datetime.now(timezone.utc)
    await db.flush()

    # 4. Acuses y entregas
    await create_acknowledgments(db, period, snapshot, payload)
    deliveries = await create_deliveries(db, period, snapshot)
    await db.commit()
    await db.refresh(period)

    for d in deliveries:
        dispatch.enqueue("deliver_webhook_task", str(d.id))
    dispatch.enqueue("integrity_seal_now_task", "cierre_periodo")
    return period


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
