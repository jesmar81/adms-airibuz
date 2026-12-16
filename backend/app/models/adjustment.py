import enum
import uuid
from datetime import datetime, timezone
from typing import Optional
from sqlalchemy import Boolean, String, Integer, DateTime, ForeignKey, CheckConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.models.base import Base


class AdjustmentType(str, enum.Enum):
    AGREGAR = "agregar"
    EDITAR = "editar"
    DESACTIVAR = "desactivar"


class AdjustmentStatus(str, enum.Enum):
    PENDIENTE = "pendiente"
    APROBADO = "aprobado"
    RECHAZADO = "rechazado"


class AttendanceAdjustment(Base):
    __tablename__ = "attendance_adjustments"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tipo_ajuste: Mapped[str] = mapped_column(String(20), nullable=False)
    attendance_log_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("attendance_logs.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    pin: Mapped[str] = mapped_column(String(30), nullable=False, index=True)
    fecha_hora_ajuste: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    sentido: Mapped[int] = mapped_column(Integer, nullable=False)  # 0: entrada, 1: salida, etc.
    # Solo para "Terminar jornada": el resto del horario es permiso con goce (no se descuenta).
    con_goce_sueldo: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false", nullable=False)
    motivo: Mapped[str] = mapped_column(String(500), nullable=False)
    status: Mapped[str] = mapped_column(String(20), default=AdjustmentStatus.PENDIENTE.value, nullable=False, index=True)

    solicitado_por_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("user_profiles.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    fecha_solicitud: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    aprobado_por_user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("user_profiles.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    fecha_aprobacion: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    motivo_rechazo: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    # Relaciones
    attendance_log: Mapped[Optional["AttendanceLog"]] = relationship("AttendanceLog")
    solicitado_por: Mapped["UserProfileModel"] = relationship("UserProfileModel", foreign_keys=[solicitado_por_user_id])
    aprobado_por: Mapped[Optional["UserProfileModel"]] = relationship("UserProfileModel", foreign_keys=[aprobado_por_user_id])
