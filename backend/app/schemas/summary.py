import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import List, Optional
from pydantic import BaseModel, ConfigDict
from app.models.summary import SummaryStatus


class AttendanceSummaryResponse(BaseModel):
    id: uuid.UUID
    fecha: date
    employee_pin: str
    employee_name: Optional[str] = None
    shift_name: Optional[str] = None
    entrada: Optional[datetime] = None
    salida: Optional[datetime] = None
    horas_trabajadas: Decimal
    horas_comida: Optional[Decimal] = Decimal("0.00")
    horas_extra: Optional[Decimal] = Decimal("0.00")
    horas_extra_dobles: Optional[Decimal] = Decimal("0.00")
    horas_extra_triples: Optional[Decimal] = Decimal("0.00")
    es_festivo: Optional[bool] = False
    salida_automatica_aplicada: Optional[bool] = False
    retardo_minutos: int
    status: SummaryStatus
    incident_id: Optional[uuid.UUID] = None
    tipo_incidencia: Optional[str] = None
    numero_incapacidad_imss: Optional[str] = None
    con_goce_sueldo: Optional[bool] = None
    notes: Optional[str] = None
    calculated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class SummaryRecalculateRequest(BaseModel):
    fecha_inicio: date
    fecha_fin: date
    employee_pins: Optional[List[str]] = None
