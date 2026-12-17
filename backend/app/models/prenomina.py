import uuid
from datetime import date, datetime, timezone
from typing import Optional

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


def _now() -> datetime:
    return datetime.now(timezone.utc)


class PayrollPeriodSnapshot(Base):
    """Versión cerrada e inmutable de la pre-nómina de un periodo (lo que se envió a nómina)."""

    __tablename__ = "payroll_period_snapshots"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    period_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("payroll_periods.id", ondelete="RESTRICT"), nullable=False, index=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    payload: Mapped[str] = mapped_column(Text, nullable=False)
    payload_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    empleados: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    seal_id: Mapped[Optional[uuid.UUID]] = mapped_column(UUID(as_uuid=True), nullable=True)
    created_by: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)

    __table_args__ = (UniqueConstraint("period_id", "version", name="uq_period_snapshot_version"),)


class PayrollConcept(Base):
    """Catálogo de conceptos de incidencias y su clave en el sistema de nómina (Frappe)."""

    __tablename__ = "payroll_concepts"

    codigo: Mapped[str] = mapped_column(String(40), primary_key=True)
    nombre: Mapped[str] = mapped_column(String(150), nullable=False)
    tipo: Mapped[str] = mapped_column(String(20), nullable=False)  # percepcion | deduccion | informativo
    unidad: Mapped[str] = mapped_column(String(20), nullable=False)  # minutos | dias | eventos
    clave_externa: Mapped[Optional[str]] = mapped_column(String(60), nullable=True)
    activo: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    orden: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, onupdate=_now, nullable=False)


class WebhookEndpoint(Base):
    __tablename__ = "webhook_endpoints"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    nombre: Mapped[str] = mapped_column(String(100), nullable=False)
    url: Mapped[str] = mapped_column(Text, nullable=False)
    secret_enc: Mapped[str] = mapped_column(Text, nullable=False)
    headers_enc: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    eventos: Mapped[list] = mapped_column(JSONB, nullable=False, default=lambda: ["prenomina.tiempos", "prenomina.incidencias", "prenomina.cierre", "correccion.resuelta"])
    activo: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, onupdate=_now, nullable=False)


class WebhookDelivery(Base):
    __tablename__ = "webhook_deliveries"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    endpoint_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("webhook_endpoints.id", ondelete="RESTRICT"), nullable=False)
    period_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("payroll_periods.id", ondelete="RESTRICT"), nullable=False, index=True)
    snapshot_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("payroll_period_snapshots.id", ondelete="RESTRICT"), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    evento: Mapped[str] = mapped_column(String(60), nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(200), nullable=False)
    body_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="pendiente", nullable=False)
    attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    response_status: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    response_body: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    last_error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    next_attempt_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)
    delivered_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    body: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # cuerpo congelado (prenomina.cierre)
    correction_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("correction_requests.id", ondelete="RESTRICT"), nullable=True)

    __table_args__ = (UniqueConstraint("endpoint_id", "idempotency_key", name="uq_webhook_delivery"),)


class PayrollAcknowledgment(Base):
    """Acuse impreso y firmado por el trabajador de su registro semanal (base de la prueba plena)."""

    __tablename__ = "payroll_acknowledgments"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    period_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("payroll_periods.id", ondelete="RESTRICT"), nullable=False, index=True)
    snapshot_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("payroll_period_snapshots.id", ondelete="RESTRICT"), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    pin: Mapped[str] = mapped_column(String(30), nullable=False)
    folio: Mapped[str] = mapped_column(String(40), nullable=False, unique=True)
    documento_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(30), default="pendiente", nullable=False)
    observaciones: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    capturado_por: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)
    capturado_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)

    __table_args__ = (UniqueConstraint("period_id", "version", "pin", name="uq_payroll_ack"),)


class CorrectionRequest(Base):
    """Reclamación del trabajador sobre su semana publicada (portal de Frappe, en persona o en el acuse).
    No se borra; una vez resuelta no cambia (trigger fn_correction_guard). Queda en la bitácora."""
    __tablename__ = "correction_requests"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    folio: Mapped[str] = mapped_column(String(40), nullable=False, unique=True)
    solicitud_id: Mapped[Optional[str]] = mapped_column(String(80), nullable=True, unique=True)
    origen: Mapped[str] = mapped_column(String(20), nullable=False)  # frappe | presencial | acuse
    period_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("payroll_periods.id", ondelete="RESTRICT"), nullable=False, index=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    pin: Mapped[str] = mapped_column(String(30), nullable=False)
    fecha: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    tipo: Mapped[str] = mapped_column(String(30), nullable=False)
    hora_propuesta: Mapped[Optional[str]] = mapped_column(String(5), nullable=True)
    sentido_propuesto: Mapped[Optional[str]] = mapped_column(String(30), nullable=True)
    motivo: Mapped[str] = mapped_column(Text, nullable=False)
    solicitado_por: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)
    solicitado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    referencia: Mapped[Optional[dict]] = mapped_column(JSONB, nullable=True)
    body_sha256: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    estatus: Mapped[str] = mapped_column(String(20), default="pendiente", nullable=False)
    resuelto_por: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)
    resuelto_en: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    comentario: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    resolucion: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    resolucion_sha256: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    capturado_por: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, nullable=False)
