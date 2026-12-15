import uuid
from datetime import time
from typing import Optional

from sqlalchemy import Boolean, ForeignKey, Integer, Time, UniqueConstraint, CheckConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin


class ShiftDaySchedule(Base, TimestampMixin):
    """
    Horario específico por día de la semana de un turno (entrada, salida, comida y descanso).

    Si un turno tiene filas en esta tabla, los días laborales del turno son EXACTAMENTE los días
    capturados aquí y cada día usa su propio horario. Si no tiene filas, el turno usa su horario
    general (hora_entrada/hora_salida/comida/picnic) para todos sus `dias_laborales`.

    `*_descontable` = el trabajador puede salir y disponer de ese tiempo, por lo que NO cuenta como
    jornada efectiva (LFT Art. 64). Si no puede salir, el descanso es tiempo efectivo de trabajo.
    """

    __tablename__ = "shift_day_schedules"

    shift_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("shifts.id", ondelete="CASCADE"), nullable=False, index=True
    )
    dia_semana: Mapped[int] = mapped_column(Integer, nullable=False)  # 1=lunes .. 7=domingo
    hora_entrada: Mapped[time] = mapped_column(Time, nullable=False)
    hora_salida: Mapped[time] = mapped_column(Time, nullable=False)

    hora_inicio_comida: Mapped[Optional[time]] = mapped_column(Time, nullable=True)
    hora_fin_comida: Mapped[Optional[time]] = mapped_column(Time, nullable=True)
    minutos_comida: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    comida_descontable: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    hora_inicio_descanso: Mapped[Optional[time]] = mapped_column(Time, nullable=True)
    hora_fin_descanso: Mapped[Optional[time]] = mapped_column(Time, nullable=True)
    minutos_descanso: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    descanso_descontable: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    __table_args__ = (
        UniqueConstraint("shift_id", "dia_semana", name="uq_shift_day_schedule"),
        CheckConstraint("dia_semana BETWEEN 1 AND 7", name="ck_shift_day_schedule_dia"),
        CheckConstraint("minutos_comida >= 0 AND minutos_descanso >= 0", name="ck_shift_day_schedule_minutos"),
    )

    shift: Mapped["Shift"] = relationship("Shift", back_populates="day_schedules")
