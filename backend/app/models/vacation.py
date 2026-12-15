import uuid
from datetime import date
from decimal import Decimal
from typing import Optional

from sqlalchemy import String, Date, Numeric, ForeignKey, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin


class VacationInitialBalance(Base, TimestampMixin):
    """
    Registro auditable del saldo inicial de vacaciones y días disfrutados previamente
    para colaboradores que ya contaban con antigüedad o historial en sistemas anteriores.
    """
    __tablename__ = "vacation_initial_balances"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    biometric_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("biometric_users.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
        index=True,
    )
    dias_saldo_inicial: Mapped[Decimal] = mapped_column(
        Numeric(6, 2),
        nullable=False,
        default=Decimal("0.00"),
    )
    dias_disfrutados_previos: Mapped[Decimal] = mapped_column(
        Numeric(6, 2),
        nullable=False,
        default=Decimal("0.00"),
    )
    dias_extra: Mapped[Decimal] = mapped_column(
        Numeric(6, 2),
        nullable=False,
        default=Decimal("0.00"),
    )
    fecha_corte: Mapped[date] = mapped_column(
        Date,
        nullable=False,
        default=date.today,
    )
    notas: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
    )
    registrado_por: Mapped[Optional[str]] = mapped_column(
        String(100),
        nullable=True,
    )

    user: Mapped["BiometricUser"] = relationship(back_populates="vacation_initial_balance")
