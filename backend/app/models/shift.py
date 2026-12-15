import uuid
from datetime import time, date
from typing import List, Optional
from sqlalchemy import String, Integer, Time, Boolean, Date, ForeignKey
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.models.base import Base, TimestampMixin


class Shift(Base, TimestampMixin):
    __tablename__ = "shifts"

    nombre: Mapped[str] = mapped_column(String(100), nullable=False)
    hora_entrada: Mapped[time] = mapped_column(Time, nullable=False)
    hora_salida: Mapped[time] = mapped_column(Time, nullable=False)
    tolerancia_minutos: Mapped[int] = mapped_column(Integer, default=10, nullable=False)
    retardo_mayor_minutos: Mapped[int] = mapped_column(Integer, default=30, nullable=False)
    dias_laborales: Mapped[list] = mapped_column(JSONB, default=lambda: [1, 2, 3, 4, 5], nullable=False)  # 1=Lun .. 7=Dom
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    salida_automatica: Mapped[bool] = mapped_column(Boolean, default=False, nullable=True)
    # hora_entrada/hora_salida/dias_laborales son un RESUMEN sincronizado del horario por día
    # (shift_day_schedules), que es la única fuente del horario, comida y descanso.

    user_shifts: Mapped[List["UserShift"]] = relationship(back_populates="shift")
    summaries: Mapped[List["AttendanceSummary"]] = relationship(back_populates="shift")
    break_overrides: Mapped[List["BreakScheduleOverride"]] = relationship(back_populates="shift")
    day_schedules: Mapped[List["ShiftDaySchedule"]] = relationship(
        "ShiftDaySchedule",
        back_populates="shift",
        cascade="all, delete-orphan",
        order_by="ShiftDaySchedule.dia_semana",
    )


class UserShift(Base, TimestampMixin):
    __tablename__ = "user_shifts"

    biometric_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("biometric_users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    shift_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("shifts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)

    user: Mapped["BiometricUser"] = relationship(back_populates="user_shifts")
    shift: Mapped["Shift"] = relationship(back_populates="user_shifts")
