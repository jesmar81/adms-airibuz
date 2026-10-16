import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Optional
from sqlalchemy import String, Date, DateTime, Numeric, ForeignKey, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.models.base import Base, TimestampMixin


class OvertimeAuthorization(Base, TimestampMixin):
    """
    Registro y autorización de tiempo extraordinario (LFT México Art. 66, 67, 68).
    Permite a RRHH auditar checadas manuales posteriores a la jornada y autorizarlas
    con las reglas legales (máx 3h/día, máx 3 días/sem; dobles hasta 9h semanales, triples excedente).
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
    horas_detectadas: Mapped[Decimal] = mapped_column(Numeric(5, 2), default=Decimal("0.00"), nullable=False)
    horas_autorizadas: Mapped[Decimal] = mapped_column(Numeric(5, 2), default=Decimal("0.00"), nullable=False)
    tipo: Mapped[str] = mapped_column(String(20), default="doble", nullable=False)  # 'doble', 'triple'
    status: Mapped[str] = mapped_column(String(20), default="pendiente", nullable=False)  # 'pendiente', 'aprobado', 'rechazado'
    motivo: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    aprobado_por: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    aprobado_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        UniqueConstraint("biometric_user_id", "fecha", name="uq_overtime_user_date"),
    )

    user: Mapped["BiometricUser"] = relationship(back_populates="overtime_authorizations")
