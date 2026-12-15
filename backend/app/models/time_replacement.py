import uuid
from datetime import date, datetime, timezone
from typing import Optional
from sqlalchemy import String, Integer, Date, DateTime, ForeignKey, CheckConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.models.base import Base


class TimeReplacementPermit(Base):
    __tablename__ = "time_replacement_permits"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    biometric_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("biometric_users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    employee_pin: Mapped[str] = mapped_column(String(30), nullable=False, index=True)
    fecha_incidencia: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    minutos_autorizados: Mapped[int] = mapped_column(Integer, nullable=False)
    minutos_repuestos: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    fecha_reposicion: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    motivo: Mapped[str] = mapped_column(String(500), nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="pendiente", nullable=False, index=True)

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

    user: Mapped["BiometricUser"] = relationship("BiometricUser")
    solicitado_por: Mapped["UserProfileModel"] = relationship("UserProfileModel", foreign_keys=[solicitado_por_user_id])
    aprobado_por: Mapped[Optional["UserProfileModel"]] = relationship("UserProfileModel", foreign_keys=[aprobado_por_user_id])
