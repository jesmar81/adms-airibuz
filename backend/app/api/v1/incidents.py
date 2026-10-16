import uuid
from datetime import date, datetime, timedelta, timezone
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import get_current_user, get_db
from app.models.incident import EmployeeIncident, OFFICIAL_INCIDENT_CATALOG
from app.models.user import BiometricUser
from app.schemas.auth import UserProfile
from app.schemas.incident import (
    IncidentCatalogItem,
    EmployeeIncidentCreate,
    EmployeeIncidentUpdate,
    EmployeeIncidentResponse,
    IncidentDaysCalculationResponse,
)
from app.services.vacation_service import calculate_incident_days_breakdown
from app.workers.tasks.summary_calculator import calculate_daily_summary_async

router = APIRouter(prefix="/incidents", tags=["Catálogo e Incidencias de Asistencia"])


@router.get("/catalog", response_model=List[IncidentCatalogItem])
async def get_incident_catalog(
    current_user: UserProfile = Depends(get_current_user),
):
    """
    Retorna el catálogo oficial normativo de incidencias laborales conforme a LFT e IMSS:
    Falta Injustificada (default), Incapacidades IMSS (Riesgo de Trabajo y Enfermedad General),
    Faltas Justificadas (con/sin sueldo), Permisos, Vacaciones y Suspensiones.
    """
    return [IncidentCatalogItem(**item) for item in OFFICIAL_INCIDENT_CATALOG]


@router.get("/calculate-days", response_model=IncidentDaysCalculationResponse)
async def calculate_incident_days(
    biometric_user_id: uuid.UUID = Query(..., description="ID del colaborador"),
    fecha_inicio: date = Query(..., description="Fecha de inicio"),
    fecha_fin: date = Query(..., description="Fecha de fin"),
    tipo_incidencia: str = Query("vacaciones", description="Tipo de incidencia a computar"),
    db: AsyncSession = Depends(get_db),
    current_user: UserProfile = Depends(get_current_user),
):
    """
    Evalúa en tiempo real los días hábiles/laborales, días de descanso y festivos
    según el horario y turno asignado al trabajador.
    """
    if fecha_fin < fecha_inicio:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="La fecha fin no puede ser anterior a la fecha de inicio.",
        )
    try:
        breakdown = await calculate_incident_days_breakdown(
            db=db,
            biometric_user_id=biometric_user_id,
            fecha_inicio=fecha_inicio,
            fecha_fin=fecha_fin,
            tipo_incidencia=tipo_incidencia,
        )
        return IncidentDaysCalculationResponse(**breakdown)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))


@router.get("", response_model=List[EmployeeIncidentResponse])
async def list_incidents(
    biometric_user_id: Optional[uuid.UUID] = Query(None),
    employee_pin: Optional[str] = Query(None),
    tipo_incidencia: Optional[str] = Query(None),
    fecha_inicio: Optional[date] = Query(None),
    fecha_fin: Optional[date] = Query(None),
    status_filter: Optional[str] = Query(None, alias="status"),
    solo_incapacidades: bool = Query(False),
    db: AsyncSession = Depends(get_db),
    current_user: UserProfile = Depends(get_current_user),
):
    """
    Lista incidencias registradas con filtros por colaborador, tipo, fechas y estado.
    """
    stmt = (
        select(EmployeeIncident)
        .options(selectinload(EmployeeIncident.user))
        .order_by(EmployeeIncident.fecha_inicio.desc(), EmployeeIncident.created_at.desc())
    )

    if biometric_user_id:
        stmt = stmt.where(EmployeeIncident.biometric_user_id == biometric_user_id)
    if employee_pin:
        stmt = stmt.where(EmployeeIncident.employee_pin == employee_pin)
    if tipo_incidencia:
        stmt = stmt.where(EmployeeIncident.tipo_incidencia == tipo_incidencia)
    if fecha_inicio:
        stmt = stmt.where(EmployeeIncident.fecha_fin >= fecha_inicio)
    if fecha_fin:
        stmt = stmt.where(EmployeeIncident.fecha_inicio <= fecha_fin)
    if status_filter:
        stmt = stmt.where(EmployeeIncident.status == status_filter)
    if solo_incapacidades:
        stmt = stmt.where(EmployeeIncident.tipo_incidencia.like("incapacidad%"))

    res = await db.execute(stmt)
    records = res.scalars().all()

    output = []
    for inc in records:
        emp_name = None
        if inc.user:
            if inc.user.nombres:
                emp_name = f"{inc.user.nombres} {inc.user.apellido_paterno or ''} {inc.user.apellido_materno or ''}".strip()
            else:
                emp_name = inc.user.nombre_reloj or inc.user.name
        emp_name = emp_name or f"PIN {inc.employee_pin}"

        output.append(
            EmployeeIncidentResponse(
                id=inc.id,
                biometric_user_id=inc.biometric_user_id,
                employee_pin=inc.employee_pin,
                employee_name=emp_name,
                tipo_incidencia=inc.tipo_incidencia,
                fecha_inicio=inc.fecha_inicio,
                fecha_fin=inc.fecha_fin,
                dias_duracion=inc.dias_duracion,
                dias_laborales=getattr(inc, "dias_laborales", inc.dias_duracion),
                dias_naturales=getattr(inc, "dias_naturales", inc.dias_duracion),
                dias_descanso=getattr(inc, "dias_descanso", 0),
                dias_festivos=getattr(inc, "dias_festivos", 0),
                numero_incapacidad_imss=inc.numero_incapacidad_imss,
                ramo_seguro=inc.ramo_seguro,
                control_incapacidad=inc.control_incapacidad,
                porcentaje_subsidio=inc.porcentaje_subsidio,
                con_goce_sueldo=inc.con_goce_sueldo,
                descuenta_septimo_dia=inc.descuenta_septimo_dia,
                motivo=inc.motivo,
                diagnostico=inc.diagnostico,
                observaciones=inc.observaciones,
                status=inc.status,
                registrado_por=inc.registrado_por,
                aprobado_por=inc.aprobado_por,
                created_at=inc.created_at,
                updated_at=inc.updated_at,
            )
        )

    return output


@router.post("", response_model=EmployeeIncidentResponse, status_code=status.HTTP_201_CREATED)
async def create_incident(
    payload: EmployeeIncidentCreate,
    db: AsyncSession = Depends(get_db),
    current_user: UserProfile = Depends(get_current_user),
):
    """
    Registra una incidencia de asistencia para un colaborador.
    Si la incidencia es de tipo Incapacidad (Riesgo de Trabajo, Enfermedad General o Maternidad),
    el campo 'numero_incapacidad_imss' es OBLIGATORIO por normativa del IMSS y LFT.
    Al crearse, recalcula automáticamente los resúmenes diarios del colaborador en el rango de fechas.
    """
    user = await db.get(BiometricUser, payload.biometric_user_id)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Colaborador no encontrado en el sistema biométrico.",
        )

    # Buscar configuración en el catálogo
    cat_entry = next((c for c in OFFICIAL_INCIDENT_CATALOG if c["codigo"] == payload.tipo_incidencia), None)

    # Validar número de incapacidad si corresponde
    if payload.tipo_incidencia.startswith("incapacidad"):
        if not payload.numero_incapacidad_imss or not payload.numero_incapacidad_imss.strip():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="El Número de Incapacidad del IMSS es obligatorio para justificar incapacidades médicas.",
            )

    breakdown = await calculate_incident_days_breakdown(
        db=db,
        biometric_user_id=user.id,
        fecha_inicio=payload.fecha_inicio,
        fecha_fin=payload.fecha_fin,
        tipo_incidencia=payload.tipo_incidencia,
    )
    dias_duracion = breakdown["dias_efectivos"]

    # Asignar defaults del catálogo si no se especifican
    con_goce = payload.con_goce_sueldo if payload.con_goce_sueldo is not None else (cat_entry["con_goce_sueldo"] if cat_entry else False)
    descuenta_7mo = payload.descuenta_septimo_dia if payload.descuenta_septimo_dia is not None else (cat_entry["descuenta_septimo_dia"] if cat_entry else False)
    ramo_seg = payload.ramo_seguro or (cat_entry.get("ramo_seguro_default") if cat_entry else None)
    porcentaje_sub = payload.porcentaje_subsidio if payload.porcentaje_subsidio is not None else (cat_entry.get("porcentaje_subsidio") if cat_entry else None)

    registrado_por = current_user.full_name or current_user.username
    aprobado_por = registrado_por if payload.status == "aprobado" else None

    incident = EmployeeIncident(
        id=uuid.uuid4(),
        biometric_user_id=user.id,
        employee_pin=user.pin,
        tipo_incidencia=payload.tipo_incidencia,
        fecha_inicio=payload.fecha_inicio,
        fecha_fin=payload.fecha_fin,
        dias_duracion=dias_duracion,
        dias_laborales=breakdown["dias_laborales"],
        dias_naturales=breakdown["dias_totales"],
        dias_descanso=breakdown["dias_descanso"],
        dias_festivos=breakdown["dias_festivos"],
        numero_incapacidad_imss=payload.numero_incapacidad_imss.strip() if payload.numero_incapacidad_imss else None,
        ramo_seguro=ramo_seg,
        control_incapacidad=payload.control_incapacidad,
        porcentaje_subsidio=porcentaje_sub,
        con_goce_sueldo=con_goce,
        descuenta_septimo_dia=descuenta_7mo,
        motivo=payload.motivo,
        diagnostico=payload.diagnostico,
        observaciones=payload.observaciones,
        status=payload.status,
        registrado_por=registrado_por,
        aprobado_por=aprobado_por,
    )

    db.add(incident)
    await db.commit()
    await db.refresh(incident)

    # Recalcular resúmenes diarios afectados
    curr = payload.fecha_inicio
    while curr <= payload.fecha_fin:
        await calculate_daily_summary_async(target_date=curr, employee_pin=user.pin)
        curr += timedelta(days=1)

    emp_name = f"{user.nombres} {user.apellido_paterno or ''} {user.apellido_materno or ''}".strip() if user.nombres else (user.nombre_reloj or user.name or user.pin)

    return EmployeeIncidentResponse(
        id=incident.id,
        biometric_user_id=incident.biometric_user_id,
        employee_pin=incident.employee_pin,
        employee_name=emp_name,
        tipo_incidencia=incident.tipo_incidencia,
        fecha_inicio=incident.fecha_inicio,
        fecha_fin=incident.fecha_fin,
        dias_duracion=incident.dias_duracion,
        dias_laborales=incident.dias_laborales,
        dias_naturales=incident.dias_naturales,
        dias_descanso=incident.dias_descanso,
        dias_festivos=incident.dias_festivos,
        numero_incapacidad_imss=incident.numero_incapacidad_imss,
        ramo_seguro=incident.ramo_seguro,
        control_incapacidad=incident.control_incapacidad,
        porcentaje_subsidio=incident.porcentaje_subsidio,
        con_goce_sueldo=incident.con_goce_sueldo,
        descuenta_septimo_dia=incident.descuenta_septimo_dia,
        motivo=incident.motivo,
        diagnostico=incident.diagnostico,
        observaciones=incident.observaciones,
        status=incident.status,
        registrado_por=incident.registrado_por,
        aprobado_por=incident.aprobado_por,
        created_at=incident.created_at,
        updated_at=incident.updated_at,
    )


@router.put("/{incident_id}", response_model=EmployeeIncidentResponse)
async def update_incident(
    incident_id: uuid.UUID,
    payload: EmployeeIncidentUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: UserProfile = Depends(get_current_user),
):
    """
    Actualiza una incidencia registrada y recalcula los resúmenes correspondientes.
    """
    stmt = (
        select(EmployeeIncident)
        .options(selectinload(EmployeeIncident.user))
        .where(EmployeeIncident.id == incident_id)
    )
    res = await db.execute(stmt)
    incident = res.scalar_one_or_none()
    if not incident:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Incidencia no encontrada.",
        )

    old_inicio = incident.fecha_inicio
    old_fin = incident.fecha_fin

    tipo_actual = payload.tipo_incidencia or incident.tipo_incidencia
    num_imss_actual = payload.numero_incapacidad_imss if payload.numero_incapacidad_imss is not None else incident.numero_incapacidad_imss

    if tipo_actual.startswith("incapacidad"):
        if not num_imss_actual or not num_imss_actual.strip():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="El Número de Incapacidad del IMSS es obligatorio para justificar incapacidades médicas.",
            )

    if payload.tipo_incidencia is not None:
        incident.tipo_incidencia = payload.tipo_incidencia
    if payload.fecha_inicio is not None:
        incident.fecha_inicio = payload.fecha_inicio
    if payload.fecha_fin is not None:
        incident.fecha_fin = payload.fecha_fin
    if payload.numero_incapacidad_imss is not None:
        incident.numero_incapacidad_imss = payload.numero_incapacidad_imss.strip() or None
    if payload.ramo_seguro is not None:
        incident.ramo_seguro = payload.ramo_seguro
    if payload.control_incapacidad is not None:
        incident.control_incapacidad = payload.control_incapacidad
    if payload.porcentaje_subsidio is not None:
        incident.porcentaje_subsidio = payload.porcentaje_subsidio
    if payload.con_goce_sueldo is not None:
        incident.con_goce_sueldo = payload.con_goce_sueldo
    if payload.descuenta_septimo_dia is not None:
        incident.descuenta_septimo_dia = payload.descuenta_septimo_dia
    if payload.motivo is not None:
        incident.motivo = payload.motivo
    if payload.diagnostico is not None:
        incident.diagnostico = payload.diagnostico
    if payload.observaciones is not None:
        incident.observaciones = payload.observaciones
    if payload.status is not None:
        incident.status = payload.status
        if payload.status == "aprobado" and not incident.aprobado_por:
            incident.aprobado_por = current_user.full_name or current_user.username

    breakdown = await calculate_incident_days_breakdown(
        db=db,
        biometric_user_id=incident.biometric_user_id,
        fecha_inicio=incident.fecha_inicio,
        fecha_fin=incident.fecha_fin,
        tipo_incidencia=incident.tipo_incidencia,
    )
    incident.dias_duracion = breakdown["dias_efectivos"]
    incident.dias_laborales = breakdown["dias_laborales"]
    incident.dias_naturales = breakdown["dias_totales"]
    incident.dias_descanso = breakdown["dias_descanso"]
    incident.dias_festivos = breakdown["dias_festivos"]

    await db.commit()
    await db.refresh(incident)

    # Recalcular rango anterior y nuevo rango
    min_date = min(old_inicio, incident.fecha_inicio)
    max_date = max(old_fin, incident.fecha_fin)
    curr = min_date
    while curr <= max_date:
        await calculate_daily_summary_async(target_date=curr, employee_pin=incident.employee_pin)
        curr += timedelta(days=1)

    emp_name = None
    if incident.user:
        if incident.user.nombres:
            emp_name = f"{incident.user.nombres} {incident.user.apellido_paterno or ''} {incident.user.apellido_materno or ''}".strip()
        else:
            emp_name = incident.user.nombre_reloj or incident.user.name
    emp_name = emp_name or f"PIN {incident.employee_pin}"

    return EmployeeIncidentResponse(
        id=incident.id,
        biometric_user_id=incident.biometric_user_id,
        employee_pin=incident.employee_pin,
        employee_name=emp_name,
        tipo_incidencia=incident.tipo_incidencia,
        fecha_inicio=incident.fecha_inicio,
        fecha_fin=incident.fecha_fin,
        dias_duracion=incident.dias_duracion,
        dias_laborales=incident.dias_laborales,
        dias_naturales=incident.dias_naturales,
        dias_descanso=incident.dias_descanso,
        dias_festivos=incident.dias_festivos,
        numero_incapacidad_imss=incident.numero_incapacidad_imss,
        ramo_seguro=incident.ramo_seguro,
        control_incapacidad=incident.control_incapacidad,
        porcentaje_subsidio=incident.porcentaje_subsidio,
        con_goce_sueldo=incident.con_goce_sueldo,
        descuenta_septimo_dia=incident.descuenta_septimo_dia,
        motivo=incident.motivo,
        diagnostico=incident.diagnostico,
        observaciones=incident.observaciones,
        status=incident.status,
        registrado_por=incident.registrado_por,
        aprobado_por=incident.aprobado_por,
        created_at=incident.created_at,
        updated_at=incident.updated_at,
    )


@router.delete("/{incident_id}", status_code=status.HTTP_200_OK)
async def delete_incident(
    incident_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: UserProfile = Depends(get_current_user),
):
    """
    Elimina una incidencia y recalcula los resúmenes diarios del colaborador en dicho rango.
    """
    incident = await db.get(EmployeeIncident, incident_id)
    if not incident:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Incidencia no encontrada.",
        )

    f_inicio = incident.fecha_inicio
    f_fin = incident.fecha_fin
    pin = incident.employee_pin

    await db.delete(incident)
    await db.commit()

    # Recalcular resúmenes diarios afectados
    curr = f_inicio
    while curr <= f_fin:
        await calculate_daily_summary_async(target_date=curr, employee_pin=pin)
        curr += timedelta(days=1)

    return {
        "success": True,
        "message": "Incidencia eliminada y asistencias del colaborador recalculadas exitosamente.",
    }
