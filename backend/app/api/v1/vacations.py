import uuid
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_optional_current_user, get_db
from app.models.incident import EmployeeIncident
from app.models.user import BiometricUser
from app.models.vacation import VacationInitialBalance
from app.schemas.auth import UserProfile
from app.schemas.incident import IncidentDaysCalculationResponse
from app.schemas.vacation import (
    CompanyVacationsSummary,
    EmployeeVacationSummaryItem,
    EmployeeVacationLedgerResponse,
    VacationRequestCreate,
    VacationImportRequest,
    VacationImportResponse,
    VacationImportResultItem,
)
from app.services.vacation_service import (
    get_company_vacations_kpis,
    get_all_employees_vacation_summary,
    get_employee_vacation_ledger,
    calculate_incident_days_breakdown,
    get_vacation_entitlement_by_years,
    calculate_seniority,
)
from app.workers.tasks.summary_calculator import calculate_daily_summary_async
from app.core.hoy import hoy_mx

router = APIRouter(prefix="/vacations", tags=["Control de Vacaciones Enterprise"])


@router.get("/summary", response_model=CompanyVacationsSummary)
async def get_vacations_summary(
    db: AsyncSession = Depends(get_db),
    current_user: UserProfile = Depends(get_current_user),
):
    """
    Retorna los KPIs empresariales del módulo de vacaciones:
    Saldo disponible total de la plantilla, colaboradores en vacaciones hoy,
    días disfrutados en el año y solicitudes pendientes.
    """
    return await get_company_vacations_kpis(db=db)


@router.get("/employees", response_model=List[EmployeeVacationSummaryItem])
async def list_employees_vacations(
    db: AsyncSession = Depends(get_db),
    current_user: UserProfile = Depends(get_current_user),
):
    """
    Retorna el listado de colaboradores con antigüedad, días por derecho de ley,
    días disfrutados, solicitudes pendientes y saldo disponible de vacaciones.
    """
    return await get_all_employees_vacation_summary(db=db)


@router.get("/employees/{user_id}", response_model=EmployeeVacationLedgerResponse)
async def get_employee_vacation_kardex(
    user_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: UserProfile = Depends(get_current_user),
):
    """
    Retorna el kárdex detallado de vacaciones del colaborador: periodos de aniversario,
    días generados, saldo por periodo y trazabilidad histórica de todas las solicitudes.
    """
    try:
        return await get_employee_vacation_ledger(db=db, biometric_user_id=user_id)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))


@router.post("/simulate", response_model=IncidentDaysCalculationResponse)
async def simulate_vacation_request(
    payload: VacationRequestCreate,
    db: AsyncSession = Depends(get_db),
    current_user: UserProfile = Depends(get_current_user),
):
    """
    Simula en tiempo real una solicitud de vacaciones consultando el horario/turno
    del trabajador para descartar días de descanso semanal y días festivos.
    Muestra los días laborales efectivos a descontar y el saldo proyectado.
    """
    if payload.fecha_fin < payload.fecha_inicio:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="La fecha fin no puede ser anterior a la fecha de inicio.",
        )
    try:
        breakdown = await calculate_incident_days_breakdown(
            db=db,
            biometric_user_id=payload.biometric_user_id,
            fecha_inicio=payload.fecha_inicio,
            fecha_fin=payload.fecha_fin,
            tipo_incidencia="vacaciones",
        )
        return IncidentDaysCalculationResponse(**breakdown)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))


@router.post("/request", status_code=status.HTTP_201_CREATED)
async def create_vacation_request(
    payload: VacationRequestCreate,
    db: AsyncSession = Depends(get_db),
    current_user: UserProfile = Depends(get_current_user),
):
    """
    Registra y aprueba formalmente una solicitud de vacaciones enterprise:
    1. Consulta el horario del trabajador y excluye días de descanso semanal y festivos.
    2. Valida la suficiencia del saldo disponible de vacaciones.
    3. Registra la incidencia con goce de sueldo íntegro.
    4. Recalcula los resúmenes diarios de asistencia.
    """
    user = await db.get(BiometricUser, payload.biometric_user_id)
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Colaborador no encontrado.")

    if payload.fecha_fin < payload.fecha_inicio:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="La fecha fin no puede ser anterior a la fecha de inicio.")

    # Calcular desglose según horario del trabajador
    breakdown = await calculate_incident_days_breakdown(
        db=db,
        biometric_user_id=payload.biometric_user_id,
        fecha_inicio=payload.fecha_inicio,
        fecha_fin=payload.fecha_fin,
        tipo_incidencia="vacaciones",
    )

    dias_a_descontar = breakdown["dias_efectivos"]
    saldo_actual = breakdown.get("saldo_vacaciones_disponible") or 0

    if dias_a_descontar > saldo_actual:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Saldo insuficiente: La solicitud requiere {dias_a_descontar} días hábiles pero el colaborador solo cuenta con {saldo_actual} días disponibles.",
        )

    registrado_por = current_user.full_name or current_user.username

    incident = EmployeeIncident(
        id=uuid.uuid4(),
        biometric_user_id=user.id,
        employee_pin=user.pin,
        tipo_incidencia="vacaciones",
        fecha_inicio=payload.fecha_inicio,
        fecha_fin=payload.fecha_fin,
        dias_duracion=dias_a_descontar,
        dias_laborales=breakdown["dias_laborales"],
        dias_naturales=breakdown["dias_totales"],
        dias_descanso=breakdown["dias_descanso"],
        dias_festivos=breakdown["dias_festivos"],
        con_goce_sueldo=True,
        descuenta_septimo_dia=False,
        motivo=payload.motivo or "Vacaciones",
        observaciones=payload.observaciones,
        status="aprobado",
        registrado_por=registrado_por,
        aprobado_por=registrado_por,
    )

    db.add(incident)
    await db.commit()
    await db.refresh(incident)

    # Recalcular resúmenes diarios
    curr = payload.fecha_inicio
    while curr <= payload.fecha_fin:
        await calculate_daily_summary_async(target_date=curr, employee_pin=user.pin)
        curr += timedelta(days=1)

    return {
        "message": f"Vacaciones registradas exitosamente: {dias_a_descontar} días hábiles descontados ({breakdown['dias_descanso']} días de descanso y {breakdown['dias_festivos']} festivos exentos).",
        "incident_id": str(incident.id),
        "dias_descontados": dias_a_descontar,
        "dias_descanso": breakdown["dias_descanso"],
        "dias_festivos": breakdown["dias_festivos"],
        "saldo_restante": saldo_actual - dias_a_descontar,
    }


@router.get("/import/template", status_code=status.HTTP_200_OK)
async def get_vacation_import_template(
    current_user: Optional[UserProfile] = Depends(get_optional_current_user),
):
    """
    Descarga una plantilla CSV para importación de saldos iniciales / vacaciones restantes con UTF-8 BOM.
    """
    import csv
    import io

    headers = [
        "pin",
        "numero_trabajador",
        "nombre_referencia",
        "dias_saldo_restante",
        "fecha_corte",
        "observaciones",
    ]
    sample_rows = [
        ["101", "EMP-101", "JUAN CARLOS PEREZ LOPEZ", "10.0", "2026-10-16", "Carga inicial saldo disponible 2026"],
        ["102", "EMP-102", "MARIA ELENA GARCIA HERNANDEZ", "6.0", "2026-10-16", "Saldo restante tras migracion"],
    ]
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(headers)
    for row in sample_rows:
        writer.writerow(row)

    csv_data = output.getvalue()
    return Response(
        content=csv_data.encode("utf-8-sig"),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="plantilla_vacaciones_restantes.csv"'},
    )


@router.post("/import", response_model=VacationImportResponse, status_code=status.HTTP_200_OK)
async def import_vacation_balances(
    payload: VacationImportRequest,
    db: AsyncSession = Depends(get_db),
    current_user: UserProfile = Depends(get_current_user),
):
    """
    Importa o actualiza el saldo inicial y días gozados históricos de vacaciones de los colaboradores.
    """
    if not payload.items:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No se proporcionaron registros de vacaciones.")

    # Cargar todos los usuarios existentes por PIN y numero_trabajador
    res_users = await db.execute(select(BiometricUser))
    users = res_users.scalars().all()
    user_by_pin = {u.pin.strip(): u for u in users}
    user_by_num = {u.numero_trabajador.strip(): u for u in users if u.numero_trabajador}

    # Cargar saldos existentes
    res_inits = await db.execute(select(VacationInitialBalance))
    inits_by_user = {init.biometric_user_id: init for init in res_inits.scalars().all()}

    actualizados = 0
    errores = 0
    detalles: List[VacationImportResultItem] = []
    registrado_por = getattr(current_user, "username", "sistema")

    for item in payload.items:
        pin = str(item.pin or "").strip()
        num = str(item.numero_trabajador or "").strip()
        target_user = user_by_pin.get(pin) or user_by_num.get(num)

        if not target_user:
            errores += 1
            detalles.append(
                VacationImportResultItem(
                    pin=pin or num or "DESCONOCIDO",
                    employee_name=None,
                    success=False,
                    dias_saldo_asignado=None,
                    dias_disfrutados_historicos=None,
                    mensaje=f"Colaborador con PIN '{pin}' o Número '{num}' no encontrado.",
                )
            )
            continue

        emp_name = target_user.name or target_user.nombre_reloj or f"PIN {target_user.pin}"
        ref_corte = item.fecha_corte or payload.fecha_corte_default or hoy_mx()
        hire_date = target_user.fecha_alta or (target_user.created_at.date() if target_user.created_at else ref_corte)
        years, _, _ = calculate_seniority(hire_date, ref_corte)
        dias_totales_derecho = sum(get_vacation_entitlement_by_years(y) for y in range(1, years + 1))

        saldo_restante = Decimal(str(item.dias_saldo_restante))
        if item.dias_disfrutados_previos is not None:
            dias_disfrutados_prev = Decimal(str(item.dias_disfrutados_previos))
            dias_extra = max(Decimal("0.00"), saldo_restante - (Decimal(str(dias_totales_derecho)) - dias_disfrutados_prev))
        else:
            dias_disfrutados_prev = max(Decimal("0.00"), Decimal(str(dias_totales_derecho)) - saldo_restante)
            dias_extra = max(Decimal("0.00"), saldo_restante - Decimal(str(dias_totales_derecho)))

        existing_init = inits_by_user.get(target_user.id)
        if existing_init:
            existing_init.dias_saldo_inicial = saldo_restante
            existing_init.dias_disfrutados_previos = dias_disfrutados_prev
            existing_init.dias_extra = dias_extra
            existing_init.fecha_corte = ref_corte
            existing_init.notas = item.observaciones or existing_init.notas
            existing_init.registrado_por = registrado_por
        else:
            new_init = VacationInitialBalance(
                id=uuid.uuid4(),
                biometric_user_id=target_user.id,
                dias_saldo_inicial=saldo_restante,
                dias_disfrutados_previos=dias_disfrutados_prev,
                dias_extra=dias_extra,
                fecha_corte=ref_corte,
                notas=item.observaciones or "Carga inicial de saldo restante",
                registrado_por=registrado_por,
            )
            db.add(new_init)
            inits_by_user[target_user.id] = new_init

        actualizados += 1
        detalles.append(
            VacationImportResultItem(
                pin=target_user.pin,
                employee_name=emp_name,
                success=True,
                dias_saldo_asignado=saldo_restante,
                dias_disfrutados_historicos=dias_disfrutados_prev,
                mensaje=f"Saldo de {saldo_restante} días asignado correctamente (derecho acumulado: {dias_totales_derecho} d, gozados previos: {dias_disfrutados_prev} d).",
            )
        )

    await db.commit()

    return VacationImportResponse(
        total_procesados=len(payload.items),
        actualizados=actualizados,
        errores=errores,
        detalles=detalles,
    )
