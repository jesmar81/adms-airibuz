import enum
import uuid
from datetime import date, datetime, timezone
from typing import Optional, List, Dict, Any
from sqlalchemy import String, Integer, Date, DateTime, Boolean, Text, ForeignKey, Index
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.models.base import Base, TimestampMixin


class IncidentCategory(str, enum.Enum):
    FALTA = "falta"
    PERMISO = "permiso"
    INCAPACIDAD = "incapacidad"
    VACACIONES = "vacaciones"
    SUSPENSION = "suspension"
    OTRO = "otro"


# Catálogo oficial exhaustivo de incidencias LFT / IMSS / CONTPAQi / NOI
OFFICIAL_INCIDENT_CATALOG: List[Dict[str, Any]] = [
    {
        "codigo": "falta_injustificada",
        "nombre": "Falta Injustificada",
        "categoria": "falta",
        "es_default": True,
        "descripcion": "Ausencia laboral no justificada sin registro de checadas (asigna por defecto).",
        "con_goce_sueldo": False,
        "descuenta_septimo_dia": True,
        "es_incapacidad": False,
        "requiere_folio_imss": False,
        "codigo_contpaqi": "FAL",
        "codigo_noi": "FI",
    },
    {
        "codigo": "falta_justificada_sin_sueldo",
        "nombre": "Falta Justificada Sin Goce de Sueldo",
        "categoria": "falta",
        "es_default": False,
        "descripcion": "Ausencia justificada autorizada por supervisor pero no remunerada.",
        "con_goce_sueldo": False,
        "descuenta_septimo_dia": False,
        "es_incapacidad": False,
        "requiere_folio_imss": False,
        "codigo_contpaqi": "FJS",
        "codigo_noi": "FJS",
    },
    {
        "codigo": "falta_justificada_con_sueldo",
        "nombre": "Falta Justificada Con Goce de Sueldo",
        "categoria": "falta",
        "es_default": False,
        "descripcion": "Ausencia justificada con autorización de pago íntegro de salario.",
        "con_goce_sueldo": True,
        "descuenta_septimo_dia": False,
        "es_incapacidad": False,
        "requiere_folio_imss": False,
        "codigo_contpaqi": "FJC",
        "codigo_noi": "FJC",
    },
    {
        "codigo": "permiso_sin_sueldo",
        "nombre": "Permiso para Faltar Sin Goce de Sueldo",
        "categoria": "permiso",
        "es_default": False,
        "descripcion": "Permiso personal solicitado por el colaborador sin remuneración.",
        "con_goce_sueldo": False,
        "descuenta_septimo_dia": False,
        "es_incapacidad": False,
        "requiere_folio_imss": False,
        "codigo_contpaqi": "PSS",
        "codigo_noi": "PSS",
    },
    {
        "codigo": "permiso_con_sueldo",
        "nombre": "Permiso para Faltar Con Goce de Sueldo",
        "categoria": "permiso",
        "es_default": False,
        "descripcion": "Permiso oficial con goce (ej. defunción familiar, matrimonio, paternidad).",
        "con_goce_sueldo": True,
        "descuenta_septimo_dia": False,
        "es_incapacidad": False,
        "requiere_folio_imss": False,
        "codigo_contpaqi": "PCS",
        "codigo_noi": "PCS",
    },
    {
        "codigo": "vacaciones",
        "nombre": "Vacaciones",
        "categoria": "vacaciones",
        "es_default": False,
        "descripcion": "Periodo vacacional de ley con goce de salario íntegro y prima vacacional.",
        "con_goce_sueldo": True,
        "descuenta_septimo_dia": False,
        "es_incapacidad": False,
        "requiere_folio_imss": False,
        "codigo_contpaqi": "VAC",
        "codigo_noi": "VAC",
    },
    {
        "codigo": "incapacidad_riesgo_trabajo",
        "nombre": "Incapacidad por Riesgo de Trabajo",
        "categoria": "incapacidad",
        "es_default": False,
        "descripcion": "Incapacidad expedida por IMSS por accidente o enfermedad de trabajo (100% subsidio).",
        "con_goce_sueldo": False,  # El IMSS subsidia al trabajador directamente
        "descuenta_septimo_dia": False,
        "es_incapacidad": True,
        "requiere_folio_imss": True,
        "ramo_seguro_default": "riesgo_trabajo",
        "porcentaje_subsidio": 100,
        "codigo_contpaqi": "IRT",
        "codigo_noi": "IRT",
    },
    {
        "codigo": "incapacidad_enfermedad_general",
        "nombre": "Incapacidad por Enfermedad General",
        "categoria": "incapacidad",
        "es_default": False,
        "descripcion": "Incapacidad expedida por IMSS por afección no laboral (subsidio IMSS 60% desde 4to día).",
        "con_goce_sueldo": False,  # El IMSS subsidia al trabajador directamente
        "descuenta_septimo_dia": False,
        "es_incapacidad": True,
        "requiere_folio_imss": True,
        "ramo_seguro_default": "enfermedad_general",
        "porcentaje_subsidio": 60,
        "codigo_contpaqi": "IEG",
        "codigo_noi": "IEG",
    },
    {
        "codigo": "incapacidad_maternidad",
        "nombre": "Incapacidad por Maternidad",
        "categoria": "incapacidad",
        "es_default": False,
        "descripcion": "Incapacidad IMSS prenatal, postnatal o de enlace (100% subsidio).",
        "con_goce_sueldo": False,  # El IMSS subsidia al trabajador directamente
        "descuenta_septimo_dia": False,
        "es_incapacidad": True,
        "requiere_folio_imss": True,
        "ramo_seguro_default": "maternidad",
        "porcentaje_subsidio": 100,
        "codigo_contpaqi": "IMA",
        "codigo_noi": "IMA",
    },
    {
        "codigo": "suspension",
        "nombre": "Suspensión Disciplinaria",
        "categoria": "suspension",
        "es_default": False,
        "descripcion": "Sanción disciplinaria interna sin goce de sueldo.",
        "con_goce_sueldo": False,
        "descuenta_septimo_dia": True,
        "es_incapacidad": False,
        "requiere_folio_imss": False,
        "codigo_contpaqi": "SUS",
        "codigo_noi": "SUS",
    },
]


class EmployeeIncident(Base, TimestampMixin):
    """
    Registro y justificación oficial de incidencias de asistencia conforme a LFT e IMSS:
    Incapacidades con folio IMSS (Riesgo de Trabajo, Enfermedad General, Maternidad),
    Faltas injustificadas (por defecto en ausencias), faltas justificadas, permisos y vacaciones.
    """
    __tablename__ = "employee_incidents"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    biometric_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("biometric_users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    employee_pin: Mapped[str] = mapped_column(String(30), nullable=False, index=True)
    tipo_incidencia: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    fecha_inicio: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    fecha_fin: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    dias_duracion: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    dias_laborales: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    dias_naturales: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    dias_descanso: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    dias_festivos: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    # Requerido obligatoriamente si es Incapacidad IMSS
    numero_incapacidad_imss: Mapped[Optional[str]] = mapped_column(String(50), nullable=True, index=True)
    ramo_seguro: Mapped[Optional[str]] = mapped_column(String(30), nullable=True)  # 'riesgo_trabajo', 'enfermedad_general', 'maternidad'
    control_incapacidad: Mapped[Optional[str]] = mapped_column(String(30), nullable=True)  # 'inicial', 'subsecuente', 'alta', 'prenatal', 'postnatal', 'enlace'
    porcentaje_subsidio: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)

    con_goce_sueldo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    descuenta_septimo_dia: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    motivo: Mapped[str] = mapped_column(String(255), nullable=False)
    diagnostico: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    observaciones: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    status: Mapped[str] = mapped_column(String(20), default="aprobado", nullable=False)  # 'aprobado', 'pendiente', 'cancelado'
    registrado_por: Mapped[str] = mapped_column(String(100), nullable=False)
    aprobado_por: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)

    user: Mapped["BiometricUser"] = relationship(back_populates="incidents")
    summaries: Mapped[List["AttendanceSummary"]] = relationship(back_populates="incident")

    __table_args__ = (
        Index("ix_employee_incidents_user_dates", "biometric_user_id", "fecha_inicio", "fecha_fin"),
    )
