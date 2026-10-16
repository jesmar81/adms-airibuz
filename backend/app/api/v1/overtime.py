import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select, and_, func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import get_current_user, get_db
from app.models.overtime import OvertimeAuthorization
from app.models.summary import AttendanceSummary, SummaryStatus
from app.models.user import BiometricUser
from app.schemas.auth import UserProfile
from app.schemas.overtime import OvertimeApproval, OvertimeCreate, OvertimeResponse

router = APIRouter(prefix="/overtime", tags=["Tiempo Extra (LFT México)"])


def get_week_bounds(target_date: date) -> tuple[date, date]:
    """Obtiene el lunes y domingo de la semana correspondiente a una fecha dada."""
    monday = target_date - timedelta(days=target_date.weekday())  # 0=Lunes
    sunday = monday + timedelta(days=6)
    return monday, sunday


@router.get("", response_model=List[OvertimeResponse])
async def list_overtime(
    status_filter: Optional[str] = Query(None, alias="status"),
    user_id: Optional[uuid.UUID] = Query(None),
    fecha_inicio: Optional[date] = Query(None),
    fecha_fin: Optional[date] = Query(None),
    db: AsyncSession = Depends(get_db),
    current_user: UserProfile = Depends(get_current_user),
):
    """
    Lista las solicitudes y detecciones de tiempo extraordinario pendientes o evaluadas por RRHH.
    Incluye indicadores de cumplimiento de la LFT (Arts. 66, 67 y 68).
    """
    stmt = (
        select(OvertimeAuthorization)
        .options(selectinload(OvertimeAuthorization.user))
        .order_by(OvertimeAuthorization.fecha.desc(), OvertimeAuthorization.created_at.desc())
    )

    if status_filter:
        stmt = stmt.where(OvertimeAuthorization.status == status_filter)
    if user_id:
        stmt = stmt.where(OvertimeAuthorization.biometric_user_id == user_id)
    if fecha_inicio:
        stmt = stmt.where(OvertimeAuthorization.fecha >= fecha_inicio)
    if fecha_fin:
        stmt = stmt.where(OvertimeAuthorization.fecha <= fecha_fin)

    res = await db.execute(stmt)
    records = res.scalars().all()

    response_items = []
    for ot in records:
        week_start, week_end = get_week_bounds(ot.fecha)
        stmt_week = select(OvertimeAuthorization).where(
            OvertimeAuthorization.biometric_user_id == ot.biometric_user_id,
            OvertimeAuthorization.fecha >= week_start,
            OvertimeAuthorization.fecha <= week_end,
            OvertimeAuthorization.status == "aprobado",
            OvertimeAuthorization.id != ot.id,
        )
        approved_week = (await db.execute(stmt_week)).scalars().all()

        semana_horas = sum(float(a.horas_autorizadas) for a in approved_week)
        semana_dias = len({a.fecha for a in approved_week})

        warning = None
        if semana_dias >= 3:
            warning = "Límite LFT excedido: ya cuenta con 3 días de tiempo extra esta semana (Art. 66 LFT)."
        elif semana_horas >= 9:
            warning = f"Límite 9h dobles alcanzado ({semana_horas:.1f}h acumuladas). Las horas adicionales deben pagarse triples (Art. 68 LFT)."

        emp_name = None
        pin = None
        if ot.user:
            pin = ot.user.pin
            if ot.user.nombres:
                emp_name = f"{ot.user.nombres} {ot.user.apellido_paterno or ''} {ot.user.apellido_materno or ''}".strip()
            else:
                emp_name = ot.user.nombre_reloj or ot.user.name

        response_items.append(
            OvertimeResponse(
                id=ot.id,
                biometric_user_id=ot.biometric_user_id,
                employee_pin=pin,
                employee_name=emp_name,
                fecha=ot.fecha,
                horas_detectadas=float(ot.horas_detectadas),
                horas_autorizadas=float(ot.horas_autorizadas),
                tipo=ot.tipo,
                status=ot.status,
                motivo=ot.motivo,
                aprobado_por=ot.aprobado_por,
                aprobado_at=ot.aprobado_at,
                created_at=ot.created_at,
                lft_warning=warning,
                semana_horas_acumuladas=semana_horas,
                semana_dias_acumulados=semana_dias,
            )
        )

    return response_items


@router.post("", response_model=OvertimeResponse, status_code=status.HTTP_201_CREATED)
async def create_manual_overtime(
    payload: OvertimeCreate,
    db: AsyncSession = Depends(get_db),
    current_user: UserProfile = Depends(get_current_user),
):
    """
    Registra manualmente tiempo extraordinario para un colaborador en una fecha dada.
    Aplica cálculo automático de horas dobles y triples según la LFT y actualiza
    de inmediato la tarjeta de asistencia pre-nómina.
    """
    user = await db.get(BiometricUser, payload.biometric_user_id)
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Colaborador no encontrado")

    horas = payload.horas if payload.horas is not None else payload.horas_detectadas
    if not horas or horas <= Decimal("0.00"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Las horas extraordinarias deben ser mayores a cero",
        )

    # Verificar si ya existe registro para ese colaborador y fecha
    stmt = select(OvertimeAuthorization).where(
        OvertimeAuthorization.biometric_user_id == payload.biometric_user_id,
        OvertimeAuthorization.fecha == payload.fecha,
    )
    res = await db.execute(stmt)
    ot = res.scalar_one_or_none()

    # Acumulados semanales
    week_start, week_end = get_week_bounds(payload.fecha)
    stmt_week = select(OvertimeAuthorization).where(
        OvertimeAuthorization.biometric_user_id == payload.biometric_user_id,
        OvertimeAuthorization.fecha >= week_start,
        OvertimeAuthorization.fecha <= week_end,
        OvertimeAuthorization.status == "aprobado",
    )
    if ot:
        stmt_week = stmt_week.where(OvertimeAuthorization.id != ot.id)

    approved_week = (await db.execute(stmt_week)).scalars().all()
    semana_horas_previas = sum(float(a.horas_autorizadas) for a in approved_week)
    semana_dias_previos = len({a.fecha for a in approved_week})

    target_status = payload.status or "aprobado"
    tipo_calculado = payload.tipo or "auto"
    if tipo_calculado == "auto":
        if semana_horas_previas >= 9.0:
            tipo_calculado = "triple"
        else:
            tipo_calculado = "doble"

    horas_autorizadas = payload.horas_autorizadas if payload.horas_autorizadas is not None else horas
    if target_status != "aprobado":
        horas_autorizadas = Decimal("0.00")

    motivo_txt = payload.motivo or "Tiempo extra registrado manualmente"

    if not ot:
        ot = OvertimeAuthorization(
            biometric_user_id=payload.biometric_user_id,
            fecha=payload.fecha,
            horas_detectadas=horas,
            horas_autorizadas=horas_autorizadas,
            tipo=tipo_calculado,
            status=target_status,
            motivo=motivo_txt,
            aprobado_por=current_user.full_name if target_status == "aprobado" else None,
            aprobado_at=datetime.now(timezone.utc) if target_status == "aprobado" else None,
        )
        db.add(ot)
    else:
        ot.horas_detectadas = horas
        ot.horas_autorizadas = horas_autorizadas
        ot.tipo = tipo_calculado
        ot.status = target_status
        ot.motivo = motivo_txt
        if target_status == "aprobado":
            ot.aprobado_por = current_user.full_name
            ot.aprobado_at = datetime.now(timezone.utc)
        else:
            ot.aprobado_por = None
            ot.aprobado_at = None

    # Reflejar inmediatamente en attendance_summaries si está aprobado
    if target_status == "aprobado":
        stmt_sum = select(AttendanceSummary).where(
            AttendanceSummary.fecha == payload.fecha,
            AttendanceSummary.employee_pin == user.pin,
        )
        summary = (await db.execute(stmt_sum)).scalar_one_or_none()
        if not summary:
            summary = AttendanceSummary(
                fecha=payload.fecha,
                employee_pin=user.pin,
                biometric_user_id=user.id,
                horas_trabajadas=Decimal("0.00"),
                retardo_minutos=0,
                status=SummaryStatus.NORMAL,
                horas_extra=horas_autorizadas,
                notes=f"Tiempo extra manual: {horas_autorizadas}h ({tipo_calculado})",
            )
            db.add(summary)
        else:
            summary.horas_extra = horas_autorizadas
            if summary.notes:
                if "Tiempo extra" not in summary.notes:
                    summary.notes = f"{summary.notes} | Tiempo extra: {horas_autorizadas}h ({tipo_calculado})"
            else:
                summary.notes = f"Tiempo extra manual: {horas_autorizadas}h ({tipo_calculado})"

        # Clasificación legal dobles vs triples
        if tipo_calculado == "doble":
            horas_disponibles_dobles = max(0.0, 9.0 - semana_horas_previas)
            if float(horas_autorizadas) <= horas_disponibles_dobles:
                summary.horas_extra_dobles = horas_autorizadas
                summary.horas_extra_triples = Decimal("0.00")
            else:
                summary.horas_extra_dobles = Decimal(str(round(horas_disponibles_dobles, 2)))
                summary.horas_extra_triples = Decimal(str(round(float(horas_autorizadas) - horas_disponibles_dobles, 2)))
        else:
            summary.horas_extra_dobles = Decimal("0.00")
            summary.horas_extra_triples = horas_autorizadas

    await db.commit()
    await db.refresh(ot)

    emp_name = None
    if user.nombres:
        emp_name = f"{user.nombres} {user.apellido_paterno or ''} {user.apellido_materno or ''}".strip()
    else:
        emp_name = user.nombre_reloj or user.name

    warning = None
    if semana_dias_previos >= 3:
        warning = "Nota LFT: El colaborador superó los 3 días de jornada extraordinaria en la semana (Art. 66 LFT)."
    elif semana_horas_previas + float(horas_autorizadas) > 9.0:
        warning = f"Aviso LFT: Acumulado semanal ({semana_horas_previas + float(horas_autorizadas):.1f}h) excede el límite de 9h dobles (Art. 68 LFT)."

    return OvertimeResponse(
        id=ot.id,
        biometric_user_id=ot.biometric_user_id,
        employee_pin=user.pin,
        employee_name=emp_name,
        fecha=ot.fecha,
        horas_detectadas=float(ot.horas_detectadas),
        horas_autorizadas=float(ot.horas_autorizadas),
        tipo=ot.tipo,
        status=ot.status,
        motivo=ot.motivo,
        aprobado_por=ot.aprobado_por,
        aprobado_at=ot.aprobado_at,
        created_at=ot.created_at,
        lft_warning=warning,
        semana_horas_acumuladas=semana_horas_previas + (float(horas_autorizadas) if target_status == "aprobado" else 0.0),
        semana_dias_acumulados=semana_dias_previos + (1 if target_status == "aprobado" else 0),
    )


@router.put("/{overtime_id}/authorize", response_model=OvertimeResponse)
async def authorize_overtime(
    overtime_id: uuid.UUID,
    payload: OvertimeApproval,
    db: AsyncSession = Depends(get_db),
    current_user: UserProfile = Depends(get_current_user),
):
    """
    RRHH aprueba o rechaza el tiempo extraordinario detectado.
    Aplica automáticamente la clasificación 'doble' o 'triple' según la acumulación semanal (Art. 67 y 68 LFT)
    y actualiza de inmediato el registro en 'attendance_summaries'.
    """
    stmt = (
        select(OvertimeAuthorization)
        .options(selectinload(OvertimeAuthorization.user))
        .where(OvertimeAuthorization.id == overtime_id)
    )
    res = await db.execute(stmt)
    ot = res.scalar_one_or_none()
    if not ot:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Registro de tiempo extra no encontrado")

    emp_name = None
    emp_pin = None
    if ot.user:
        emp_pin = ot.user.pin
        emp_name = ot.user.nombre_reloj or ot.user.name

    if payload.action == "rechazar":
        ot.status = "rechazado"
        ot.horas_autorizadas = Decimal("0.00")
        ot.motivo = payload.motivo or "Rechazado por administración"
        ot.aprobado_por = current_user.full_name
        ot.aprobado_at = datetime.now(timezone.utc)

        stmt_sum = select(AttendanceSummary).where(
            AttendanceSummary.biometric_user_id == ot.biometric_user_id,
            AttendanceSummary.fecha == ot.fecha,
        )
        summary = (await db.execute(stmt_sum)).scalar_one_or_none()
        if summary:
            summary.horas_extra = Decimal("0.00")
            summary.horas_extra_dobles = Decimal("0.00")
            summary.horas_extra_triples = Decimal("0.00")
            if summary.notes and "Tiempo extra" in summary.notes:
                summary.notes = None

        await db.commit()
        await db.refresh(ot)
        return OvertimeResponse(
            id=ot.id,
            biometric_user_id=ot.biometric_user_id,
            employee_pin=emp_pin,
            employee_name=emp_name,
            fecha=ot.fecha,
            horas_detectadas=float(ot.horas_detectadas),
            horas_autorizadas=0.0,
            tipo=ot.tipo,
            status=ot.status,
            motivo=ot.motivo,
            aprobado_por=ot.aprobado_por,
            aprobado_at=ot.aprobado_at,
            created_at=ot.created_at,
        )

    horas_a_autorizar = payload.horas_autorizadas
    if horas_a_autorizar <= 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Las horas autorizadas deben ser mayores a cero",
        )

    week_start, week_end = get_week_bounds(ot.fecha)
    stmt_week = select(OvertimeAuthorization).where(
        OvertimeAuthorization.biometric_user_id == ot.biometric_user_id,
        OvertimeAuthorization.fecha >= week_start,
        OvertimeAuthorization.fecha <= week_end,
        OvertimeAuthorization.status == "aprobado",
        OvertimeAuthorization.id != ot.id,
    )
    approved_week = (await db.execute(stmt_week)).scalars().all()
    semana_horas_previas = sum(float(a.horas_autorizadas) for a in approved_week)
    semana_dias_previos = len({a.fecha for a in approved_week})

    tipo_calculado = payload.tipo
    if semana_horas_previas >= 9.0:
        tipo_calculado = "triple"
    else:
        tipo_calculado = "doble"

    ot.status = "aprobado"
    ot.horas_autorizadas = horas_a_autorizar
    ot.tipo = tipo_calculado
    ot.motivo = payload.motivo or "Tiempo extra autorizado conforme a LFT"
    ot.aprobado_por = current_user.full_name
    ot.aprobado_at = datetime.now(timezone.utc)

    stmt_sum = select(AttendanceSummary).where(
        AttendanceSummary.biometric_user_id == ot.biometric_user_id,
        AttendanceSummary.fecha == ot.fecha,
    )
    summary = (await db.execute(stmt_sum)).scalar_one_or_none()
    if summary:
        summary.horas_extra = horas_a_autorizar
        if tipo_calculado == "doble":
            horas_disponibles_dobles = max(0.0, 9.0 - semana_horas_previas)
            if float(horas_a_autorizar) <= horas_disponibles_dobles:
                summary.horas_extra_dobles = horas_a_autorizar
                summary.horas_extra_triples = Decimal("0.00")
            else:
                summary.horas_extra_dobles = Decimal(str(round(horas_disponibles_dobles, 2)))
                summary.horas_extra_triples = Decimal(str(round(float(horas_a_autorizar) - horas_disponibles_dobles, 2)))
        else:
            summary.horas_extra_dobles = Decimal("0.00")
            summary.horas_extra_triples = horas_a_autorizar

        summary.notes = f"Tiempo extra autorizado: {horas_a_autorizar}h ({tipo_calculado})"

    await db.commit()
    await db.refresh(ot)

    warning = None
    if semana_dias_previos >= 3:
        warning = "Nota LFT: El colaborador superó los 3 días de jornada extraordinaria semanal (Art. 66 LFT)."

    return OvertimeResponse(
        id=ot.id,
        biometric_user_id=ot.biometric_user_id,
        employee_pin=emp_pin,
        employee_name=emp_name,
        fecha=ot.fecha,
        horas_detectadas=float(ot.horas_detectadas),
        horas_autorizadas=float(ot.horas_autorizadas),
        tipo=ot.tipo,
        status=ot.status,
        motivo=ot.motivo,
        aprobado_por=ot.aprobado_por,
        aprobado_at=ot.aprobado_at,
        created_at=ot.created_at,
        lft_warning=warning,
        semana_horas_acumuladas=semana_horas_previas + float(horas_a_autorizar),
        semana_dias_acumulados=semana_dias_previos + 1,
    )


@router.delete("/{overtime_id}")
async def delete_overtime(
    overtime_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: UserProfile = Depends(get_current_user),
):
    """
    Elimina un registro de tiempo extraordinario y restablece los cálculos en la pre-nómina.
    """
    stmt = select(OvertimeAuthorization).where(OvertimeAuthorization.id == overtime_id)
    res = await db.execute(stmt)
    ot = res.scalar_one_or_none()
    if not ot:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Registro no encontrado")

    stmt_sum = select(AttendanceSummary).where(
        AttendanceSummary.biometric_user_id == ot.biometric_user_id,
        AttendanceSummary.fecha == ot.fecha,
    )
    summary = (await db.execute(stmt_sum)).scalar_one_or_none()
    if summary:
        summary.horas_extra = Decimal("0.00")
        summary.horas_extra_dobles = Decimal("0.00")
        summary.horas_extra_triples = Decimal("0.00")
        if summary.notes and "Tiempo extra" in summary.notes:
            summary.notes = None

    await db.delete(ot)
    await db.commit()
    return {"success": True, "message": "Registro de tiempo extra eliminado"}
