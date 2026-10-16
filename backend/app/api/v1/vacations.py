import uuid
from datetime import date, datetime, timedelta
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_db
from app.models.incident import EmployeeIncident
from app.models.user import BiometricUser
from app.schemas.auth import UserProfile
from app.schemas.incident import IncidentDaysCalculationResponse
from app.schemas.vacation import (
    CompanyVacationsSummary,
    EmployeeVacationSummaryItem,
    EmployeeVacationLedgerResponse,
    VacationRequestCreate,
)
from app.services.vacation_service import (
    get_company_vacations_kpis,
    get_all_employees_vacation_summary,
    get_employee_vacation_ledger,
    calculate_incident_days_breakdown,
)
from app.workers.tasks.summary_calculator import calculate_daily_summary_async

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
