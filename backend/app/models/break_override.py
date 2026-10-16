import uuid
from datetime import date, datetime, time
from typing import Optional
from sqlalchemy import String, Date, DateTime, Time, Integer, ForeignKey
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.models.base import Base, TimestampMixin


class BreakScheduleOverride(Base, TimestampMixin):
    """
    Registro y autorización de cambios o desplazamientos extraordinarios
    en horarios de comida o descansos/picnic autorizados por Supervisor o Superadmin.
    """
    __tablename__ = "break_schedule_overrides"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    biometric_user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("biometric_users.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    shift_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("shifts.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    fecha: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    tipo: Mapped[str] = mapped_column(String(50), default="picnic", nullable=False)  # 'picnic', 'comida', o cualquier nombre/tipo de pausa
    pausa_id: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    hora_inicio_autorizada: Mapped[time] = mapped_column(Time, nullable=False)
    hora_fin_autorizada: Mapped[time] = mapped_column(Time, nullable=False)
    minutos_autorizados: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    motivo: Mapped[str] = mapped_column(String(255), nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="aprobado", nullable=False)  # 'aprobado', 'pendiente', 'rechazado'
    autorizado_por: Mapped[str] = mapped_column(String(100), nullable=False)
    rol_autorizador: Mapped[str] = mapped_column(String(30), default="supervisor", nullable=False)  # 'supervisor', 'admin'
    aprobado_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    user: Mapped[Optional["BiometricUser"]] = relationship(back_populates="break_overrides")
    shift: Mapped[Optional["Shift"]] = relationship(back_populates="break_overrides")
