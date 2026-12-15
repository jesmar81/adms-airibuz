from datetime import date, time
from typing import List, Optional

from pydantic import BaseModel, Field, field_validator, model_validator


class DayScheduleIn(BaseModel):
    dia_semana: int = Field(..., ge=1, le=7, description="1=lunes .. 7=domingo")
    hora_entrada: time
    hora_salida: time
    hora_inicio_comida: Optional[time] = None
    hora_fin_comida: Optional[time] = None
    minutos_comida: int = Field(0, ge=0, le=240)
    comida_descontable: bool = True
    hora_inicio_descanso: Optional[time] = None
    hora_fin_descanso: Optional[time] = None
    minutos_descanso: int = Field(0, ge=0, le=240)
    descanso_descontable: bool = False

    @field_validator("hora_entrada", "hora_salida", "hora_inicio_comida", "hora_fin_comida",
                     "hora_inicio_descanso", "hora_fin_descanso")
    @classmethod
    def _no_seconds(cls, v):
        # Los horarios se capturan a minuto exacto: se descartan segundos para evitar descuadres.
        return v.replace(second=0, microsecond=0) if v else v

    @model_validator(mode="after")
    def _derive_minutes(self):
        # Si se capturan horas de inicio/fin, los minutos se derivan de ellas (no se confía en un número suelto).
        from app.core.labor_law import span_minutes
        if self.hora_inicio_comida and self.hora_fin_comida:
            self.minutos_comida = span_minutes(self.hora_inicio_comida, self.hora_fin_comida)
        if self.hora_inicio_descanso and self.hora_fin_descanso:
            self.minutos_descanso = span_minutes(self.hora_inicio_descanso, self.hora_fin_descanso)
        return self


class DayScheduleOut(DayScheduleIn):
    model_config = {"from_attributes": True}


class DaySchedulesPayload(BaseModel):
    dias: List[DayScheduleIn] = Field(default_factory=list)
    forzar: bool = Field(
        False,
        description="Guardar aunque no cumpla la semana ACTUAL (requiere rol admin). Nunca recomendado.",
    )

    @model_validator(mode="after")
    def _unique_days(self):
        seen = [d.dia_semana for d in self.dias]
        if len(seen) != len(set(seen)):
            raise ValueError("Cada día de la semana solo puede capturarse una vez.")
        return self


class CompliancePreviewIn(BaseModel):
    dias: List[DayScheduleIn]
    anios: List[int] = Field(default_factory=lambda: [2026, 2027, 2028, 2029, 2030])


class WeekStartIn(BaseModel):
    dia_inicio_semana: int = Field(..., ge=1, le=7)


class LimitsQuery(BaseModel):
    fecha: date
