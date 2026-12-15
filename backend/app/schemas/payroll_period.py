import uuid
from datetime import date, datetime
from typing import List, Optional, Dict, Any
from pydantic import BaseModel, ConfigDict


class PayrollPeriodBase(BaseModel):
    nombre: str
    tipo: str = "quincenal"  # 'semanal', 'quincenal', 'catorcenal', 'mensual'
    fecha_inicio: date
    fecha_fin: date
    notas: Optional[str] = None


class PayrollPeriodCreate(PayrollPeriodBase):
    pass


class PayrollPeriodResponse(PayrollPeriodBase):
    id: uuid.UUID
    status: str = "abierto"  # 'abierto', 'cerrado'
    cerrado_por: Optional[str] = None
    cerrado_at: Optional[datetime] = None
    version: Optional[int] = 0
    motivo_reapertura: Optional[str] = None
    reabierto_por: Optional[str] = None
    reabierto_at: Optional[datetime] = None
    enviado_at: Optional[datetime] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)


class PayrollEmployeeConsolidated(BaseModel):
    user_id: Optional[uuid.UUID] = None
    pin: str
    numero_trabajador: Optional[str] = None
    employee_name: str
    rfc: Optional[str] = None
    curp: Optional[str] = None
    nss_imss: Optional[str] = None
    salario_diario: Optional[float] = 0.0
    salario_diario_cotizacion: Optional[float] = 0.0
    dias_trabajados: int = 0
    dias_descanso: int = 0
    dias_festivos: int = 0
    dias_festivos_laborados: int = 0
    faltas: int = 0
    faltas_injustificadas: int = 0
    faltas_justificadas: int = 0
    incapacidades: int = 0
    vacaciones: int = 0
    permisos: int = 0
    retardos: int = 0
    retardo_minutos_total: int = 0
    incidencias: int = 0
    horas_trabajadas_total: float = 0.0
    horas_comida_total: float = 0.0
    horas_extra_dobles_total: float = 0.0
    horas_extra_triples_total: float = 0.0
    dias_pagaderos: float = 0.0


class PayrollPeriodDetailResponse(BaseModel):
    period: PayrollPeriodResponse
    employees: List[PayrollEmployeeConsolidated]
    totales: Dict[str, Any]
