import enum
import uuid
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Optional
from sqlalchemy import String, Integer, Date, DateTime, Numeric, Enum, Text, ForeignKey, UniqueConstraint, Boolean
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.models.base import Base


class SummaryStatus(str, enum.Enum):
    NORMAL = "normal"
    RETARDO = "retardo"
    FALTA = "falta"
    INCIDENCIA = "incidencia"
    DIA_LIBRE = "dia_libre"
    JUSTIFICADO = "justificado"
    FESTIVO = "festivo"
    FESTIVO_LABORADO = "festivo_laborado"
    PENDIENTE_REVISION = "pendiente_revision"


class AttendanceSummary(Base):
    __tablename__ = "attendance_summaries"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    fecha: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    employee_pin: Mapped[str] = mapped_column(String(30), nullable=False, index=True)
    biometric_user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("biometric_users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    shift_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("shifts.id", ondelete="SET NULL"), nullable=True
    )
    entrada: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    salida: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    horas_trabajadas: Mapped[Decimal] = mapped_column(Numeric(5, 2), default=Decimal("0.00"), nullable=False)
    horas_comida: Mapped[Optional[Decimal]] = mapped_column(Numeric(4, 2), default=Decimal("0.00"), nullable=True)
    horas_extra: Mapped[Optional[Decimal]] = mapped_column(Numeric(5, 2), default=Decimal("0.00"), nullable=True)
    horas_extra_dobles: Mapped[Optional[Decimal]] = mapped_column(Numeric(5, 2), default=Decimal("0.00"), nullable=True)
    horas_extra_triples: Mapped[Optional[Decimal]] = mapped_column(Numeric(5, 2), default=Decimal("0.00"), nullable=True)
    es_festivo: Mapped[Optional[bool]] = mapped_column(Boolean, default=False, nullable=True)
    salida_automatica_aplicada: Mapped[Optional[bool]] = mapped_column(Boolean, default=False, nullable=True)
    retardo_minutos: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    # Snapshots en segundos enteros y cálculo exacto de días pagaderos (AUD-003, AUD-008)
    retardo_segundos: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    salida_anticipada_segundos: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    laborado_segundos: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    comida_segundos: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    duracion_turno_segundos: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    minutos_no_laborados: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    dias_pagaderos: Mapped[Decimal] = mapped_column(Numeric(6, 4), default=Decimal("1.0000"), nullable=False)

    status: Mapped[SummaryStatus] = mapped_column(
        Enum(SummaryStatus, values_callable=lambda x: [e.value for e in x], name="summary_status_enum"),
        default=SummaryStatus.NORMAL,
        nullable=False,
    )
    incident_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("employee_incidents.id", ondelete="SET NULL"), nullable=True, index=True
    )
    tipo_incidencia: Mapped[Optional[str]] = mapped_column(String(50), nullable=True, index=True)
    numero_incapacidad_imss: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    con_goce_sueldo: Mapped[Optional[bool]] = mapped_column(Boolean, nullable=True)

    # Valores exactos en minutos enteros para pre-nómina (evitan redondeos de horas decimales)
    minutos_retardo_descontados: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    minutos_salida_anticipada: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    minutos_extra_autorizados: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    minutos_extra_dobles: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    minutos_extra_triples: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    minutos_programados: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    alertas_legales: Mapped[list] = mapped_column(JSONB, default=list, server_default="[]", nullable=False)

    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    calculated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False
    )

    __table_args__ = (
        UniqueConstraint("fecha", "employee_pin", name="uq_fecha_employee_pin"),
    )

    user: Mapped[Optional["BiometricUser"]] = relationship(back_populates="summaries")
    shift: Mapped[Optional["Shift"]] = relationship(back_populates="summaries")
    incident: Mapped[Optional["EmployeeIncident"]] = relationship(back_populates="summaries")
