import uuid
from datetime import date, datetime
from typing import Optional
from sqlalchemy import String, Date, DateTime, Integer, ForeignKey, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.models.base import Base, TimestampMixin


class OvertimeAuthorization(Base, TimestampMixin):
    """
    Registro y autorización de tiempo extraordinario (LFT México Art. 66, 67, 68).
    Solo registra minutos detectados/autorizados; la clasificación dobles/triples se hace por semana
    en summary_calculator.recalculate_week_overtime() con app.core.labor_law.
    """
    __tablename__ = "overtime_authorizations"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    biometric_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("biometric_users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    fecha: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    minutos_detectados: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    minutos_autorizados: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    tipo: Mapped[str] = mapped_column(String(20), default="doble", nullable=False)  # 'doble', 'triple'
    status: Mapped[str] = mapped_column(String(20), default="pendiente", nullable=False)  # 'pendiente', 'aprobado', 'rechazado'
    motivo: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    aprobado_por: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    aprobado_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        UniqueConstraint("biometric_user_id", "fecha", name="uq_overtime_user_date"),
    )

    user: Mapped["BiometricUser"] = relationship(back_populates="overtime_authorizations")
