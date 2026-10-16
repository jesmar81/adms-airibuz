import uuid
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from typing import List, Dict, Any
from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import get_current_user, get_db
from app.core.config import settings
from app.models.payroll_period import PayrollPeriod
from app.models.summary import AttendanceSummary, SummaryStatus
from app.models.user import BiometricUser
from app.schemas.auth import UserProfile
from app.schemas.payroll_period import (
    PayrollPeriodCreate,
    PayrollPeriodResponse,
    PayrollEmployeeConsolidated,
    PayrollPeriodDetailResponse,
)
from app.workers.tasks.summary_calculator import sanitize_consecutive_punches
from app.services.payroll_exporter import (
    generate_contpaqi_incidencias_layout,
    generate_aspel_noi_layout,
    generate_prenomina_excel_csv,
)

router = APIRouter(prefix="/payroll-periods", tags=["Periodos de Nómina & Cierres"])


async def compute_period_consolidated(
    period: PayrollPeriod,
    db: AsyncSession,
) -> tuple[List[PayrollEmployeeConsolidated], List[AttendanceSummary], Dict[str, BiometricUser], Dict[str, Any]]:
    """Calcula las métricas consolidadas de asistencia y pre-nómina para un periodo."""
    # 1. Obtener colaboradores
    stmt_users = select(BiometricUser).order_by(BiometricUser.pin.asc())
    res_users = await db.execute(stmt_users)
    users = res_users.scalars().all()
    users_map = {u.pin: u for u in users}

    # 2. Obtener resúmenes de asistencia en el rango de fechas
    stmt_sum = (
        select(AttendanceSummary)
        .where(
            AttendanceSummary.fecha >= period.fecha_inicio,
            AttendanceSummary.fecha <= period.fecha_fin,
        )
        .order_by(AttendanceSummary.fecha.asc())
    )
    res_sum = await db.execute(stmt_sum)
    summaries = res_sum.scalars().all()

    # Agrupar por PIN
    summaries_by_pin: Dict[str, List[AttendanceSummary]] = {}
    for s in summaries:
        summaries_by_pin.setdefault(s.employee_pin, []).append(s)

    employees_consolidated: List[PayrollEmployeeConsolidated] = []

    total_hrs_trabajadas = 0.0
    total_hrs_dobles = 0.0
    total_hrs_triples = 0.0
    total_faltas = 0
    total_retardos = 0

    # Considerar usuarios que tengan checadas o estén activos
    for u in users:
        emp_sums = summaries_by_pin.get(u.pin, [])
        if not emp_sums and not u.is_active:
            continue

        d_trab = 0
        d_desc = 0
        d_fest = 0
        d_fest_lab = 0
        faltas = 0
        faltas_injustificadas = 0
        faltas_justificadas = 0
        incapacidades = 0
        vacaciones = 0
        permisos = 0
        retardos = 0
        ret_mins = 0
        incidencias = 0
        h_trab = 0.0
        h_com = 0.0
        h_dobles = 0.0
        h_triples = 0.0

        for s in emp_sums:
            st = s.status.value if hasattr(s.status, "value") else str(s.status)
            tipo_inc = s.tipo_incidencia or ""

            if st in ("normal", "retardo"):
                d_trab += 1
            elif st == "dia_libre":
                d_desc += 1
            elif st == "festivo":
                d_fest += 1
            elif st == "festivo_laborado":
                d_fest_lab += 1
                d_trab += 1
            elif st == "falta":
                faltas += 1
                faltas_injustificadas += 1
            elif st == "justificado":
                if tipo_inc == "vacaciones":
                    vacaciones += 1
                elif tipo_inc.startswith("incapacidad"):
                    incapacidades += 1
                elif "permiso" in tipo_inc:
                    permisos += 1
                elif "justificada" in tipo_inc:
                    faltas_justificadas += 1
                else:
                    incidencias += 1
            elif st == "incidencia":
                incidencias += 1
                # AUD-003: Si el empleado tiene horas trabajadas devengadas (ej. retardo mayor), cuenta como día trabajado
                if s.horas_trabajadas and float(s.horas_trabajadas) > 0:
                    d_trab += 1
            elif st == "pendiente_revision":
                incidencias += 1

            if s.retardo_minutos and s.retardo_minutos > 0:
                retardos += 1
                ret_mins += s.retardo_minutos

            h_trab += float(s.horas_trabajadas or 0)
            h_com += float(s.horas_comida or 0)
            h_dobles += float(s.horas_extra_dobles or 0)
            h_triples += float(s.horas_extra_triples or 0)

        # AUD-003: Días pagaderos = suma exacta de dias_pagaderos de cada resumen si existe
        has_summary_pagaderos = any(getattr(s, "dias_pagaderos", None) is not None for s in emp_sums)
        if has_summary_pagaderos:
            d_pag_dec = sum(Decimal(str(getattr(s, "dias_pagaderos", 0) or 0)) for s in emp_sums)
            d_pagaderos = float(d_pag_dec.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP))
        else:
            d_pag_incidencias = vacaciones
            for s in emp_sums:
                st = s.status.value if hasattr(s.status, "value") else str(s.status)
                if st == "justificado" and s.con_goce_sueldo and s.tipo_incidencia != "vacaciones":
                    d_pag_incidencias += 1
            d_pagaderos = float(d_trab + d_desc + d_fest + d_pag_incidencias)

        total_hrs_trabajadas += h_trab
        total_hrs_dobles += h_dobles
        total_hrs_triples += h_triples
        total_faltas += faltas
        total_retardos += retardos

        full_name = None
        if u.nombres:
            full_name = f"{u.nombres} {u.apellido_paterno or ''} {u.apellido_materno or ''}".strip()
        else:
            full_name = u.nombre_reloj or u.name or f"Colaborador {u.pin}"

        employees_consolidated.append(
            PayrollEmployeeConsolidated(
                user_id=u.id,
                pin=u.pin,
                numero_trabajador=u.numero_trabajador,
                employee_name=full_name,
                rfc=u.rfc,
                curp=u.curp,
                nss_imss=u.nss_imss,
                salario_diario=float(u.salario_diario or 0),
                salario_diario_cotizacion=float(u.salario_diario_cotizacion or 0),
                dias_trabajados=d_trab,
                dias_descanso=d_desc,
                dias_festivos=d_fest,
                dias_festivos_laborados=d_fest_lab,
                faltas=faltas,
                faltas_injustificadas=faltas_injustificadas,
                faltas_justificadas=faltas_justificadas,
                incapacidades=incapacidades,
                vacaciones=vacaciones,
                permisos=permisos,
                retardos=retardos,
                retardo_minutos_total=ret_mins,
                incidencias=incidencias,
                horas_trabajadas_total=round(h_trab, 2),
                horas_comida_total=round(h_com, 2),
                horas_extra_dobles_total=round(h_dobles, 2),
                horas_extra_triples_total=round(h_triples, 2),
                dias_pagaderos=round(d_pagaderos, 4) if d_pagaderos % 1 != 0 else round(d_pagaderos, 1),
            )
        )

    total_jornadas_pendientes = sum(
        1 for s in summaries if (getattr(s, "status", None) == SummaryStatus.PENDIENTE_REVISION or str(getattr(s, "status", "")) == "pendiente_revision")
    )

    totales = {
        "total_colaboradores": len(employees_consolidated),
        "total_horas_trabajadas": round(total_hrs_trabajadas, 2),
        "total_horas_extra_dobles": round(total_hrs_dobles, 2),
        "total_horas_extra_triples": round(total_hrs_triples, 2),
        "total_faltas": total_faltas,
        "total_retardos": total_retardos,
        "total_incapacidades": sum(e.incapacidades for e in employees_consolidated),
        "total_vacaciones": sum(e.vacaciones for e in employees_consolidated),
        "total_faltas_justificadas": sum(e.faltas_justificadas for e in employees_consolidated),
        "total_permisos": sum(e.permisos for e in employees_consolidated),
        "jornadas_pendientes": total_jornadas_pendientes,
    }

    return employees_consolidated, summaries, users_map, totales


@router.get("", response_model=List[PayrollPeriodResponse])
async def list_payroll_periods(
    db: AsyncSession = Depends(get_db),
    current_user: UserProfile = Depends(get_current_user),
):
    """Lista todos los periodos de nómina registrados."""
    stmt = select(PayrollPeriod).order_by(PayrollPeriod.fecha_inicio.desc())
    res = await db.execute(stmt)
    return res.scalars().all()


@router.post("", response_model=PayrollPeriodResponse, status_code=status.HTTP_201_CREATED)
async def create_payroll_period(
    payload: PayrollPeriodCreate,
    db: AsyncSession = Depends(get_db),
    current_user: UserProfile = Depends(get_current_user),
):
    """Crea un nuevo periodo de nómina (semanal, quincenal o mensual)."""
    if payload.fecha_fin < payload.fecha_inicio:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="La fecha de fin no puede ser anterior a la fecha de inicio.",
        )

    period = PayrollPeriod(
        id=uuid.uuid4(),
        nombre=payload.nombre,
        tipo=payload.tipo,
        fecha_inicio=payload.fecha_inicio,
        fecha_fin=payload.fecha_fin,
        status="abierto",
        notas=payload.notas,
    )
    db.add(period)
    await db.commit()
    await db.refresh(period)
    return period


@router.get("/{period_id}", response_model=PayrollPeriodDetailResponse)
async def get_payroll_period_detail(
    period_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: UserProfile = Depends(get_current_user),
):
    """Obtiene la tarjeta de pre-nómina consolidada del periodo con métricas de cada colaborador."""
    period = await db.get(PayrollPeriod, period_id)
    if not period:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Periodo no encontrado.")

    employees, _, _, totales = await compute_period_consolidated(period, db)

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
    Cierra y bloquea oficialmente el periodo de nómina para auditoría.
    Bloquea el cierre si existen jornadas pendientes de revisión (AUD-003).
    """
    period = await db.get(PayrollPeriod, period_id)
    if not period:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Periodo no encontrado.")

    # Validar que no existan jornadas pendientes de revisión (omisión de salida sin auto-exit)
    _, _, _, totales = await compute_period_consolidated(period, db)
    pendientes = totales.get("jornadas_pendientes", 0)
    if pendientes > 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"No se puede cerrar el periodo de nómina porque existen {pendientes} jornada(s) pendiente(s) de revisión (omisión de checadas de salida). Deben resolverse mediante solicitudes de ajuste antes del cierre.",
        )

    period.status = "cerrado"
    period.cerrado_por = current_user.full_name or current_user.username
    period.cerrado_at = datetime.now(timezone.utc)

    await db.commit()
    await db.refresh(period)
    return period


@router.put("/{period_id}/reopen", response_model=PayrollPeriodResponse)
async def reopen_payroll_period(
    period_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: UserProfile = Depends(get_current_user),
):
    """
    Reabre un periodo previamente cerrado para realizar correcciones extraordinarias.
    """
    period = await db.get(PayrollPeriod, period_id)
    if not period:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Periodo no encontrado.")

    period.status = "abierto"
    period.cerrado_por = None
    period.cerrado_at = None

    await db.commit()
    await db.refresh(period)
    return period


@router.delete("/{period_id}")
async def delete_payroll_period(
    period_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: UserProfile = Depends(get_current_user),
):
    """Elimina un periodo de nómina."""
    period = await db.get(PayrollPeriod, period_id)
    if not period:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Periodo no encontrado.")

    await db.delete(period)
    await db.commit()
    return {"success": True, "message": "Periodo eliminado exitosamente."}


@router.get("/{period_id}/export/contpaqi")
async def export_contpaqi_layout(
    period_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: UserProfile = Depends(get_current_user),
):
    """Genera y descarga el archivo de incidencias compatible con CONTPAQi Nóminas."""
    period = await db.get(PayrollPeriod, period_id)
    if not period:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Periodo no encontrado.")

    period_resp = PayrollPeriodResponse.model_validate(period)
    _, summaries, users_map, totales = await compute_period_consolidated(period, db)

    pendientes = totales.get("jornadas_pendientes", 0)
    if pendientes > 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"No se puede exportar el layout de incidencias porque existen {pendientes} jornada(s) pendiente(s) de revisión.",
        )

    content = generate_contpaqi_incidencias_layout(period_resp, summaries, users_map)
    clean_name = period.nombre.replace(" ", "_").replace("/", "-")

    return Response(
        content=content,
        media_type="text/plain; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="CONTPAQi_incidencias_{clean_name}.txt"'},
    )


@router.get("/{period_id}/export/noi")
async def export_aspel_noi_layout(
    period_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: UserProfile = Depends(get_current_user),
):
    """Genera y descarga el archivo de movimientos a la nómina compatible con Aspel NOI."""
    period = await db.get(PayrollPeriod, period_id)
    if not period:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Periodo no encontrado.")

    period_resp = PayrollPeriodResponse.model_validate(period)
    _, summaries, users_map, totales = await compute_period_consolidated(period, db)

    pendientes = totales.get("jornadas_pendientes", 0)
    if pendientes > 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"No se puede exportar el layout de Aspel NOI porque existen {pendientes} jornada(s) pendiente(s) de revisión.",
        )

    content = generate_aspel_noi_layout(period_resp, summaries, users_map)
    clean_name = period.nombre.replace(" ", "_").replace("/", "-")

    return Response(
        content=content,
        media_type="text/plain; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="Aspel_NOI_{clean_name}.txt"'},
    )


@router.get("/{period_id}/export/excel")
async def export_prenomina_excel(
    period_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: UserProfile = Depends(get_current_user),
):
    """Genera y descarga la tarjeta consolidada de Pre-Nómina en CSV UTF-8 con BOM para Microsoft Excel."""
    period = await db.get(PayrollPeriod, period_id)
    if not period:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Periodo no encontrado.")

    period_resp = PayrollPeriodResponse.model_validate(period)
    employees, _, _, totales = await compute_period_consolidated(period, db)

    pendientes = totales.get("jornadas_pendientes", 0)
    if pendientes > 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"No se puede exportar la pre-nómina porque existen {pendientes} jornada(s) pendiente(s) de revisión.",
        )

    content = generate_prenomina_excel_csv(period_resp, employees)
    clean_name = period.nombre.replace(" ", "_").replace("/", "-")

    return Response(
        content=content.encode("utf-8"),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="PreNomina_{clean_name}.csv"'},
    )


@router.get("/{period_id}/employee/{pin}/pdf")
async def export_employee_attendance_pdf(
    period_id: uuid.UUID,
    pin: str,
    db: AsyncSession = Depends(get_db),
    current_user: UserProfile = Depends(get_current_user),
):
    """
    Genera la tarjeta checadora oficial en PDF con horarios, entradas, salidas, comida y firmas (LFT)
    para un colaborador específico en el periodo.
    """
    import zoneinfo
    from app.models.attendance import AttendanceLog
    from app.services.payroll_pdf_service import generate_employee_attendance_pdf

    period = await db.get(PayrollPeriod, period_id)
    if not period:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Periodo no encontrado.")

    stmt_user = select(BiometricUser).where(BiometricUser.pin == pin).limit(1)
    res_user = await db.execute(stmt_user)
    user = res_user.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Colaborador con PIN {pin} no encontrado.")

    # 1. Obtener resúmenes del periodo para este colaborador
    stmt_sum = (
        select(AttendanceSummary)
        .options(selectinload(AttendanceSummary.shift))
        .where(
            AttendanceSummary.employee_pin == pin,
            AttendanceSummary.fecha >= period.fecha_inicio,
            AttendanceSummary.fecha <= period.fecha_fin,
        )
        .order_by(AttendanceSummary.fecha.asc())
    )
    res_sum = await db.execute(stmt_sum)
    summaries = res_sum.scalars().all()

    # 2. Obtener checadas en el rango de fechas
    mx_tz = zoneinfo.ZoneInfo("America/Mexico_City")
    start_dt = datetime.combine(period.fecha_inicio, datetime.min.time()).replace(tzinfo=mx_tz)
    end_dt = datetime.combine(period.fecha_fin, datetime.max.time()).replace(tzinfo=mx_tz)

    stmt_logs = (
        select(AttendanceLog)
        .where(
            AttendanceLog.pin == pin,
            AttendanceLog.punch_time >= start_dt,
            AttendanceLog.punch_time <= end_dt,
        )
        .order_by(AttendanceLog.punch_time.asc())
    )
    res_logs = await db.execute(stmt_logs)
    raw_logs = res_logs.scalars().all()
    debounce_sec = getattr(settings, "ATTENDANCE_DEBOUNCE_SECONDS", 60)
    logs = sanitize_consecutive_punches(raw_logs, debounce_seconds=debounce_sec)

    period_resp = PayrollPeriodResponse.model_validate(period)
    pdf_bytes = generate_employee_attendance_pdf(period_resp, user, summaries, logs)

    clean_name = period.nombre.replace(" ", "_").replace("/", "-")
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="Tarjeta_Asistencia_{pin}_{clean_name}.pdf"'},
    )


@router.get("/{period_id}/export/pdf")
async def export_payroll_period_batch_pdf(
    period_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: UserProfile = Depends(get_current_user),
):
    """
    Genera el expediente completo en PDF de todos los colaboradores del periodo para firma e impresión en lote.
    Cada trabajador cuenta con su propia hoja con desglose día por día y bloque de firmas LFT.
    """
    import zoneinfo
    from app.models.attendance import AttendanceLog
    from app.services.payroll_pdf_service import generate_payroll_period_batch_pdf

    period = await db.get(PayrollPeriod, period_id)
    if not period:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Periodo no encontrado.")

    # Validar que no existan jornadas pendientes de revisión (AUD-003)
    _, _, _, totales = await compute_period_consolidated(period, db)
    pendientes = totales.get("jornadas_pendientes", 0)
    if pendientes > 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"No se puede exportar el expediente en PDF porque existen {pendientes} jornada(s) pendiente(s) de revisión.",
        )

    # 1. Obtener todos los colaboradores
    stmt_users = select(BiometricUser).order_by(BiometricUser.pin.asc())
    res_users = await db.execute(stmt_users)
    users = res_users.scalars().all()

    # 2. Obtener resúmenes de asistencia
    stmt_sum = (
        select(AttendanceSummary)
        .options(selectinload(AttendanceSummary.shift))
        .where(
            AttendanceSummary.fecha >= period.fecha_inicio,
            AttendanceSummary.fecha <= period.fecha_fin,
        )
        .order_by(AttendanceSummary.fecha.asc())
    )
    res_sum = await db.execute(stmt_sum)
    summaries = res_sum.scalars().all()

    # 3. Obtener checadas
    mx_tz = zoneinfo.ZoneInfo("America/Mexico_City")
    start_dt = datetime.combine(period.fecha_inicio, datetime.min.time()).replace(tzinfo=mx_tz)
    end_dt = datetime.combine(period.fecha_fin, datetime.max.time()).replace(tzinfo=mx_tz)

    stmt_logs = (
        select(AttendanceLog)
        .where(
            AttendanceLog.punch_time >= start_dt,
            AttendanceLog.punch_time <= end_dt,
        )
        .order_by(AttendanceLog.punch_time.asc())
    )
    res_logs = await db.execute(stmt_logs)
    raw_logs = res_logs.scalars().all()
    debounce_sec = getattr(settings, "ATTENDANCE_DEBOUNCE_SECONDS", 60)
    logs = sanitize_consecutive_punches(raw_logs, debounce_seconds=debounce_sec)

    period_resp = PayrollPeriodResponse.model_validate(period)
    pdf_bytes = generate_payroll_period_batch_pdf(period_resp, users, summaries, logs)

    clean_name = period.nombre.replace(" ", "_").replace("/", "-")
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="Expediente_Firmas_Lote_{clean_name}.pdf"'},
    )

