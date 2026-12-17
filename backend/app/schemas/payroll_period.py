import uuid
from datetime import date, datetime
from typing import List, Optional, Dict, Any
from pydantic import BaseModel, ConfigDict


class PayrollPeriodBase(BaseModel):
    nombre: str
    tipo: str = "semanal"
    fecha_inicio: date
    fecha_fin: date
    notas: Optional[str] = None


class PayrollPeriodResponse(PayrollPeriodBase):
    id: uuid.UUID
    status: str = "abierto"  # abierto | publicado | cerrado | enviado
    cerrado_por: Optional[str] = None
    cerrado_at: Optional[datetime] = None
    version: Optional[int] = 0
    motivo_reapertura: Optional[str] = None
    reabierto_por: Optional[str] = None
    reabierto_at: Optional[datetime] = None
    enviado_at: Optional[datetime] = None
    publicado_por: Optional[str] = None
    publicado_at: Optional[datetime] = None
    reclamaciones_hasta: Optional[datetime] = None
    cierre_programado: Optional[datetime] = None
    cierre_bloqueo: Optional[str] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)


class PayrollEmployeeConsolidated(BaseModel):
    pin: str
    numero_trabajador: Optional[str] = None
    employee_name: str
    rfc: Optional[str] = None
    curp: Optional[str] = None
    nss_imss: Optional[str] = None
    dias_trabajados: int = 0
    dias_descanso: int = 0
    dias_festivos: int = 0
    dias_festivos_laborados: int = 0
    faltas: int = 0
    faltas_justificadas: int = 0
    incapacidades: int = 0
    vacaciones: int = 0
    permisos: int = 0
    retardos: int = 0
    jornadas_pendientes: int = 0
    minutos_programados: int = 0
    minutos_laborados: int = 0
    minutos_retardo: int = 0
    minutos_salida_anticipada: int = 0
    minutos_no_laborados: int = 0
    minutos_extra_dobles: int = 0
    minutos_extra_triples: int = 0


class PayrollPeriodDetailResponse(BaseModel):
    period: PayrollPeriodResponse
    employees: List[PayrollEmployeeConsolidated]
    totales: Dict[str, Any]
