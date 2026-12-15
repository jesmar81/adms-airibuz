import uuid
from datetime import date, datetime, timedelta
from decimal import Decimal, ROUND_HALF_UP
from typing import List, Optional, Tuple, Dict, Any

from sqlalchemy import select, and_, or_, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import BiometricUser
from app.models.shift import Shift, UserShift
from app.models.holiday import Holiday
from app.models.incident import EmployeeIncident
from app.models.vacation import VacationInitialBalance
from app.schemas.vacation import (
    VacationPeriodLedger,
    EmployeeVacationSummaryItem,
    EmployeeVacationLedgerResponse,
    CompanyVacationsSummary,
)


def get_vacation_entitlement_by_years(years: int) -> int:
    """
    Retorna los días de vacaciones anuales de acuerdo a la antigüedad en años cumplidos:
    - Año 1: 12 días
    - Año 2: 14 días
    - Año 3: 16 días
    - Año 4: 18 días
    - Año 5: 20 días
    - Años 6 a 10: 22 días
    - Años 11 a 15: 24 días
    - Años 16 a 20: 26 días
    - Años 21 a 25: 28 días
    - Años 26 a 30: 30 días
    - Años 31 a 35: 32 días
    - Más de 35 años: 34 días
    """
    if years < 1:
        return 0
    elif years == 1:
        return 12
    elif years == 2:
        return 14
    elif years == 3:
        return 16
    elif years == 4:
        return 18
    elif years == 5:
        return 20
    elif 6 <= years <= 10:
        return 22
    elif 11 <= years <= 15:
        return 24
    elif 16 <= years <= 20:
        return 26
    elif 21 <= years <= 25:
        return 28
    elif 26 <= years <= 30:
        return 30
    elif 31 <= years <= 35:
        return 32
    else:
        return 34


def calculate_seniority(hire_date: Optional[date], as_of_date: Optional[date] = None) -> Tuple[int, int, int]:
    """
    Calcula la antigüedad exacta (años, meses, días) entre la fecha de alta y la fecha de corte.
    """
    if not hire_date:
        return 0, 0, 0
    ref_date = as_of_date or date.today()
    if ref_date < hire_date:
        return 0, 0, 0

    years = ref_date.year - hire_date.year
    months = ref_date.month - hire_date.month
    days = ref_date.day - hire_date.day

    if days < 0:
        months -= 1
        # Obtener días del mes anterior
        prev_month_year = ref_date.year if ref_date.month > 1 else ref_date.year - 1
        prev_month = ref_date.month - 1 if ref_date.month > 1 else 12
        if prev_month in (1, 3, 5, 7, 8, 10, 12):
            prev_days = 31
        elif prev_month == 2:
            prev_days = 29 if (prev_month_year % 4 == 0 and (prev_month_year % 100 != 0 or prev_month_year % 400 == 0)) else 28
        else:
            prev_days = 30
        days += prev_days

    if months < 0:
        years -= 1
        months += 12

    return max(0, years), max(0, months), max(0, days)


def format_seniority_text(years: int, months: int, days: int) -> str:
    parts = []
    if years > 0:
        parts.append(f"{years} {'año' if years == 1 else 'años'}")
    if months > 0:
        parts.append(f"{months} {'mes' if months == 1 else 'meses'}")
    if days > 0 or not parts:
        parts.append(f"{days} {'día' if days == 1 else 'días'}")
    return ", ".join(parts)


async def get_employee_active_shift(db: AsyncSession, user_id: uuid.UUID, target_date: date) -> Optional[Shift]:
    """
    Obtiene el turno activo para el usuario en una fecha específica.
    Si no tiene turno individual, obtiene el turno por defecto de la empresa.
    """
    stmt_user_shift = (
        select(Shift)
        .join(UserShift, UserShift.shift_id == Shift.id)
        .where(
            UserShift.biometric_user_id == user_id,
            UserShift.start_date <= target_date,
            (UserShift.end_date.is_(None) | (UserShift.end_date >= target_date)),
        )
        .limit(1)
    )
    res_shift = await db.execute(stmt_user_shift)
    shift = res_shift.scalar_one_or_none()

    if not shift:
        stmt_default = (
            select(Shift)
            .where(Shift.is_active.is_(True))
            .order_by(Shift.created_at.asc())
            .limit(1)
        )
        res_def = await db.execute(stmt_default)
        shift = res_def.scalar_one_or_none()

    return shift


async def calculate_incident_days_breakdown(
    db: AsyncSession,
    biometric_user_id: uuid.UUID,
    fecha_inicio: date,
    fecha_fin: date,
    tipo_incidencia: str = "vacaciones",
) -> Dict[str, Any]:
    """
    Analiza día a día el periodo seleccionado consultando el turno y días de descanso
    del trabajador, así como el catálogo de días festivos oficiales.
    Para vacaciones, los días de descanso y festivos NO se computan como días de vacaciones.
    """
    user = await db.get(BiometricUser, biometric_user_id)
    if not user:
        raise ValueError(f"Colaborador con ID {biometric_user_id} no encontrado")

    shift = await get_employee_active_shift(db, biometric_user_id, fecha_inicio)
    dias_laborales_semana = shift.dias_laborales if shift and shift.dias_laborales else [1, 2, 3, 4, 5]
    turno_nombre = shift.nombre if shift else "Turno Estándar (Lun-Vie)"

    # Obtener festivos en el rango
    stmt_holidays = select(Holiday).where(
        Holiday.fecha >= fecha_inicio,
        Holiday.fecha <= fecha_fin,
    )
    res_holidays = await db.execute(stmt_holidays)
    holidays = res_holidays.scalars().all()
    holidays_map = {h.fecha: h for h in holidays}

    dias_nombres = {
        1: "Lunes",
        2: "Martes",
        3: "Miércoles",
        4: "Jueves",
        5: "Viernes",
        6: "Sábado",
        7: "Domingo",
    }

    detalle_dias = []
    dias_totales = 0
    dias_laborales = 0
    dias_descanso = 0
    dias_festivos = 0

    curr = fecha_inicio
    while curr <= fecha_fin:
        dias_totales += 1
        weekday = curr.isoweekday()
        es_en_horario = weekday in dias_laborales_semana
        holiday_obj = holidays_map.get(curr)

        if not es_en_horario:
            es_descanso = True
            es_laboral = False
            es_festivo = False
            concepto = "descanso"
            dias_descanso += 1
        elif holiday_obj:
            es_descanso = False
            es_laboral = False
            es_festivo = True
            concepto = "festivo"
            dias_festivos += 1
        else:
            es_descanso = False
            es_laboral = True
            es_festivo = False
            concepto = "laboral"
            dias_laborales += 1

        detalle_dias.append({
            "fecha": curr,
            "dia_semana": weekday,
            "dia_nombre": dias_nombres.get(weekday, ""),
            "es_laboral": es_laboral,
            "es_descanso": es_descanso,
            "es_festivo": es_festivo,
            "concepto": concepto,
        })
        curr += timedelta(days=1)

    # Para vacaciones, solo los días laborales consumen derecho
    dias_efectivos = dias_laborales if tipo_incidencia == "vacaciones" else dias_totales

    # Calcular saldo de vacaciones si es consulta de vacaciones
    saldo_disp = None
    saldo_restante = None
    if tipo_incidencia == "vacaciones":
        ledger_info = await get_employee_vacation_balance_quick(db, biometric_user_id)
        saldo_disp = ledger_info["saldo_disponible"]
        saldo_restante = saldo_disp - dias_efectivos

    emp_name = f"{user.nombres or ''} {user.apellido_paterno or ''} {user.apellido_materno or ''}".strip()
    if not emp_name:
        emp_name = user.nombre_reloj or user.name or f"PIN {user.pin}"

    return {
        "biometric_user_id": user.id,
        "employee_pin": user.pin,
        "employee_name": emp_name,
        "turno_nombre": turno_nombre,
        "dias_laborales_semana": dias_laborales_semana,
        "fecha_inicio": fecha_inicio,
        "fecha_fin": fecha_fin,
        "dias_totales": dias_totales,
        "dias_laborales": dias_laborales,
        "dias_descanso": dias_descanso,
        "dias_festivos": dias_festivos,
        "dias_efectivos": dias_efectivos,
        "saldo_vacaciones_disponible": saldo_disp,
        "saldo_restante_estimado": saldo_restante,
        "desglose": detalle_dias,
    }


async def get_employee_vacation_balance_quick(db: AsyncSession, biometric_user_id: uuid.UUID) -> Dict[str, Any]:
    """
    Calcula rápidamente el saldo disponible de vacaciones de un colaborador.
    """
    user = await db.get(BiometricUser, biometric_user_id)
    if not user:
        return {"dias_totales_derecho": 0, "dias_disfrutados": 0, "dias_pendientes": 0, "saldo_disponible": 0}

    hire_date = user.fecha_alta or (user.created_at.date() if user.created_at else date.today())
    years, _, _ = calculate_seniority(hire_date, date.today())

    # Acumular derecho por cada año cumplido
    dias_totales_derecho = 0
    for y in range(1, years + 1):
        dias_totales_derecho += get_vacation_entitlement_by_years(y)

    # Días consumidos aprobados
    stmt_inc = select(EmployeeIncident).where(
        EmployeeIncident.biometric_user_id == user.id,
        EmployeeIncident.tipo_incidencia == "vacaciones",
    )
    res_inc = await db.execute(stmt_inc)
    all_vacs = res_inc.scalars().all()

    dias_disfrutados = sum(v.dias_duracion for v in all_vacs if v.status == "aprobado")
    dias_pendientes = sum(v.dias_duracion for v in all_vacs if v.status == "pendiente")
    saldo_disponible = max(0, dias_totales_derecho - dias_disfrutados - dias_pendientes)

    return {
        "dias_totales_derecho": dias_totales_derecho,
        "dias_disfrutados": dias_disfrutados,
        "dias_pendientes": dias_pendientes,
        "saldo_disponible": saldo_disponible,
    }


async def get_employee_vacation_ledger(
    db: AsyncSession,
    biometric_user_id: uuid.UUID,
    as_of_date: Optional[date] = None,
) -> EmployeeVacationLedgerResponse:
    """
    Genera el expediente completo y kárdex histórico de vacaciones del colaborador.
    """
    user = await db.get(BiometricUser, biometric_user_id)
    if not user:
        raise ValueError("Colaborador no encontrado")

    ref_date = as_of_date or date.today()
    hire_date = user.fecha_alta or (user.created_at.date() if user.created_at else ref_date)
    years, months, days = calculate_seniority(hire_date, ref_date)
    antiguedad_texto = format_seniority_text(years, months, days)

    # Próximo aniversario
    proximo_anio = ref_date.year if (ref_date.month, ref_date.day) < (hire_date.month, hire_date.day) else ref_date.year + 1
    try:
        proximo_aniversario = date(proximo_anio, hire_date.month, hire_date.day)
    except ValueError:
        # 29 de febrero
        proximo_aniversario = date(proximo_anio, 2, 28)
    dias_hasta_aniversario = (proximo_aniversario - ref_date).days

    # Obtener todas las solicitudes de vacaciones
    stmt_vacs = (
        select(EmployeeIncident)
        .where(
            EmployeeIncident.biometric_user_id == user.id,
            EmployeeIncident.tipo_incidencia == "vacaciones",
        )
        .order_by(EmployeeIncident.fecha_inicio.desc())
    )
    res_vacs = await db.execute(stmt_vacs)
    vacs = res_vacs.scalars().all()

    # Consultar saldo inicial si fue importado
    stmt_init = select(VacationInitialBalance).where(VacationInitialBalance.biometric_user_id == user.id)
    res_init = await db.execute(stmt_init)
    init_bal = res_init.scalar_one_or_none()

    # Total de derecho acumulado por ley
    dias_totales_derecho = sum(get_vacation_entitlement_by_years(y) for y in range(1, years + 1))

    dias_disfrutados_previos = 0
    dias_extra = 0
    if init_bal:
        dias_disfrutados_previos = int(init_bal.dias_disfrutados_previos)
        if dias_disfrutados_previos == 0 and init_bal.dias_saldo_inicial > 0:
            dias_disfrutados_previos = max(0, dias_totales_derecho - int(init_bal.dias_saldo_inicial))
        dias_extra = max(0, int(init_bal.dias_saldo_inicial) - dias_totales_derecho)

    dias_disfrutados_adms = sum(v.dias_duracion for v in vacs if v.status == "aprobado")
    dias_pendientes_total = sum(v.dias_duracion for v in vacs if v.status == "pendiente")
    dias_disfrutados_total = dias_disfrutados_previos + dias_disfrutados_adms

    # Construir kárdex periodo a periodo
    periodos: List[VacationPeriodLedger] = []
    dias_restantes_por_descontar = dias_disfrutados_total

    for y in range(1, years + 1):
        dias_p = get_vacation_entitlement_by_years(y)
        
        try:
            f_ini_p = date(hire_date.year + y - 1, hire_date.month, hire_date.day)
        except ValueError:
            f_ini_p = date(hire_date.year + y - 1, 2, 28)

        try:
            f_fin_p = date(hire_date.year + y, hire_date.month, hire_date.day) - timedelta(days=1)
        except ValueError:
            f_fin_p = date(hire_date.year + y, 2, 28)

        # Descontar días disfrutados orden FIFO (los periodos más antiguos se consumen primero)
        consumidos_en_este_periodo = min(dias_p, dias_restantes_por_descontar)
        dias_restantes_por_descontar -= consumidos_en_este_periodo
        saldo_periodo = dias_p - consumidos_en_este_periodo

        # Prescripción: 18 meses tras el fin del periodo
        fecha_prescripcion = f_fin_p + timedelta(days=548)
        if saldo_periodo <= 0:
            estado = "agotado"
        elif ref_date > fecha_prescripcion:
            estado = "prescrito"
        else:
            estado = "vigente"

        periodos.append(
            VacationPeriodLedger(
                numero_periodo=y,
                fecha_inicio_periodo=f_ini_p,
                fecha_fin_periodo=f_fin_p,
                dias_derecho=dias_p,
                dias_disfrutados=consumidos_en_este_periodo,
                dias_saldo=saldo_periodo,
                estado_periodo=estado,
            )
        )

    saldo_disponible = max(0, (dias_totales_derecho + dias_extra) - dias_disfrutados_total - dias_pendientes_total)

    # Prima vacacional estimada: Salario diario * Saldo * 25%
    salario_d = Decimal(str(user.salario_diario or 0))
    prima_estimada = (salario_d * Decimal(str(saldo_disponible)) * Decimal("0.25")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    # Turno
    shift = await get_employee_active_shift(db, user.id, ref_date)
    turno_nom = shift.nombre if shift else "Turno Estándar (Lun-Vie)"
    dias_semana = shift.dias_laborales if shift and shift.dias_laborales else [1, 2, 3, 4, 5]

    # Historial de solicitudes
    historial = []
    for v in vacs:
        historial.append({
            "id": str(v.id),
            "fecha_inicio": v.fecha_inicio.isoformat(),
            "fecha_fin": v.fecha_fin.isoformat(),
            "dias_duracion": v.dias_duracion,
            "dias_laborales": v.dias_laborales,
            "dias_naturales": v.dias_naturales,
            "dias_descanso": v.dias_descanso,
            "dias_festivos": v.dias_festivos,
            "motivo": v.motivo,
            "status": v.status,
            "registrado_por": v.registrado_por,
            "aprobado_por": v.aprobado_por,
            "created_at": v.created_at.isoformat() if v.created_at else None,
        })

    emp_name = f"{user.nombres or ''} {user.apellido_paterno or ''} {user.apellido_materno or ''}".strip()
    if not emp_name:
        emp_name = user.nombre_reloj or user.name or f"PIN {user.pin}"

    return EmployeeVacationLedgerResponse(
        biometric_user_id=user.id,
        employee_pin=user.pin,
        employee_name=emp_name,
        numero_trabajador=user.numero_trabajador,
        fecha_alta=user.fecha_alta,
        antiguedad_anios=years,
        antiguedad_meses=months,
        antiguedad_dias=days,
        antiguedad_texto=antiguedad_texto,
        dias_totales_derecho=dias_totales_derecho,
        dias_disfrutados=dias_disfrutados_total,
        dias_pendientes=dias_pendientes_total,
        saldo_disponible=saldo_disponible,
        proximo_aniversario=proximo_aniversario,
        dias_hasta_aniversario=dias_hasta_aniversario,
        salario_diario=salario_d if salario_d > 0 else None,
        prima_vacacional_estimada=prima_estimada if salario_d > 0 else None,
        turno_nombre=turno_nom,
        dias_laborales_semana=dias_semana,
        periodos=periodos,
        historial_vacaciones=historial,
    )


async def get_all_employees_vacation_summary(
    db: AsyncSession,
    as_of_date: Optional[date] = None,
) -> List[EmployeeVacationSummaryItem]:
    """
    Retorna la lista de todos los colaboradores con su resumen de vacaciones y saldos.
    """
    ref_date = as_of_date or date.today()
    stmt_users = select(BiometricUser).where(BiometricUser.is_active.is_(True)).order_by(BiometricUser.pin.asc())
    res_users = await db.execute(stmt_users)
    users = res_users.scalars().all()

    # Obtener todas las vacaciones de una sola consulta
    stmt_vacs = select(EmployeeIncident).where(EmployeeIncident.tipo_incidencia == "vacaciones")
    res_vacs = await db.execute(stmt_vacs)
    all_vacs = res_vacs.scalars().all()

    vacs_by_user: Dict[uuid.UUID, List[EmployeeIncident]] = {}
    for v in all_vacs:
        vacs_by_user.setdefault(v.biometric_user_id, []).append(v)

    # Obtener todos los saldos iniciales
    stmt_inits = select(VacationInitialBalance)
    res_inits = await db.execute(stmt_inits)
    inits_by_user = {init.biometric_user_id: init for init in res_inits.scalars().all()}

    summary_list = []
    for user in users:
        hire_date = user.fecha_alta or (user.created_at.date() if user.created_at else ref_date)
        years, months, days = calculate_seniority(hire_date, ref_date)
        antiguedad_texto = format_seniority_text(years, months, days)

        # Total derecho
        dias_totales_derecho = 0
        for y in range(1, years + 1):
            dias_totales_derecho += get_vacation_entitlement_by_years(y)

        init_bal = inits_by_user.get(user.id)
        dias_disfrutados_prev = 0
        dias_extra = 0
        if init_bal:
            dias_disfrutados_prev = int(init_bal.dias_disfrutados_previos)
            if dias_disfrutados_prev == 0 and init_bal.dias_saldo_inicial > 0:
                dias_disfrutados_prev = max(0, dias_totales_derecho - int(init_bal.dias_saldo_inicial))
            dias_extra = max(0, int(init_bal.dias_saldo_inicial) - dias_totales_derecho)

        user_vacs = vacs_by_user.get(user.id, [])
        dias_disfrutados = dias_disfrutados_prev + sum(v.dias_duracion for v in user_vacs if v.status == "aprobado")
        dias_pendientes = sum(v.dias_duracion for v in user_vacs if v.status == "pendiente")
        saldo_disponible = max(0, (dias_totales_derecho + dias_extra) - dias_disfrutados - dias_pendientes)

        proximo_anio = ref_date.year if (ref_date.month, ref_date.day) < (hire_date.month, hire_date.day) else ref_date.year + 1
        try:
            proximo_aniversario = date(proximo_anio, hire_date.month, hire_date.day)
        except ValueError:
            proximo_aniversario = date(proximo_anio, 2, 28)
        dias_hasta_aniv = (proximo_aniversario - ref_date).days

        salario_d = Decimal(str(user.salario_diario or 0))
        prima_estimada = (salario_d * Decimal(str(saldo_disponible)) * Decimal("0.25")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

        shift = await get_employee_active_shift(db, user.id, ref_date)
        turno_nom = shift.nombre if shift else "Turno Estándar (Lun-Vie)"
        dias_semana = shift.dias_laborales if shift and shift.dias_laborales else [1, 2, 3, 4, 5]

        emp_name = f"{user.nombres or ''} {user.apellido_paterno or ''} {user.apellido_materno or ''}".strip()
        if not emp_name:
            emp_name = user.nombre_reloj or user.name or f"PIN {user.pin}"

        summary_list.append(
            EmployeeVacationSummaryItem(
                biometric_user_id=user.id,
                employee_pin=user.pin,
                employee_name=emp_name,
                numero_trabajador=user.numero_trabajador,
                fecha_alta=user.fecha_alta,
                antiguedad_anios=years,
                antiguedad_meses=months,
                antiguedad_dias=days,
                antiguedad_texto=antiguedad_texto,
                dias_totales_derecho=dias_totales_derecho,
                dias_disfrutados=dias_disfrutados,
                dias_pendientes=dias_pendientes,
                saldo_disponible=saldo_disponible,
                proximo_aniversario=proximo_aniversario,
                dias_hasta_aniversario=dias_hasta_aniv,
                salario_diario=salario_d if salario_d > 0 else None,
                prima_vacacional_estimada=prima_estimada if salario_d > 0 else None,
                turno_nombre=turno_nom,
                dias_laborales_semana=dias_semana,
                is_active=user.is_active,
            )
        )

    return summary_list


async def get_company_vacations_kpis(db: AsyncSession, as_of_date: Optional[date] = None) -> CompanyVacationsSummary:
    """
    Calcula los KPIs globales del módulo de control de vacaciones para la empresa.
    """
    ref_date = as_of_date or date.today()
    employees_summary = await get_all_employees_vacation_summary(db, ref_date)

    total_colabs = len(employees_summary)
    total_dias_disponibles = sum(e.saldo_disponible for e in employees_summary)
    
    # Días disfrutados este año calendario
    year_start = date(ref_date.year, 1, 1)
    stmt_year_vacs = select(EmployeeIncident).where(
        EmployeeIncident.tipo_incidencia == "vacaciones",
        EmployeeIncident.status == "aprobado",
        EmployeeIncident.fecha_inicio >= year_start,
    )
    res_year = await db.execute(stmt_year_vacs)
    year_vacs = res_year.scalars().all()
    total_disfrutados_anio = sum(v.dias_duracion for v in year_vacs)

    # Colaboradores de vacaciones hoy
    stmt_today_vacs = select(EmployeeIncident).where(
        EmployeeIncident.tipo_incidencia == "vacaciones",
        EmployeeIncident.status == "aprobado",
        EmployeeIncident.fecha_inicio <= ref_date,
        EmployeeIncident.fecha_fin >= ref_date,
    )
    res_today = await db.execute(stmt_today_vacs)
    today_vacs = res_today.scalars().all()
    colabs_hoy = len(set(v.biometric_user_id for v in today_vacs))

    # Solicitudes pendientes
    stmt_pending = select(func.count(EmployeeIncident.id)).where(
        EmployeeIncident.tipo_incidencia == "vacaciones",
        EmployeeIncident.status == "pendiente",
    )
    res_pend = await db.execute(stmt_pending)
    solicitudes_pendientes = res_pend.scalar() or 0

    # Próximo aniversario en menos de 30 días
    colabs_prox_aniv = sum(1 for e in employees_summary if e.dias_hasta_aniversario is not None and 0 <= e.dias_hasta_aniversario <= 30)

    return CompanyVacationsSummary(
        total_colaboradores_activos=total_colabs,
        total_dias_disponibles_plantilla=total_dias_disponibles,
        total_dias_disfrutados_anio=total_disfrutados_anio,
        colaboradores_vacaciones_hoy=colabs_hoy,
        solicitudes_pendientes=solicitudes_pendientes,
        colaboradores_proximo_aniversario=colabs_prox_aniv,
    )
