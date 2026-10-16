import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Optional, List, Dict, Any
from pydantic import BaseModel, ConfigDict, Field


class VacationPeriodLedger(BaseModel):
    numero_periodo: int  # 1, 2, 3...
    fecha_inicio_periodo: date
    fecha_fin_periodo: date
    dias_derecho: int
    dias_disfrutados: int
    dias_saldo: int
    estado_periodo: str  # 'vigente', 'prescrito', 'agotado'


class EmployeeVacationSummaryItem(BaseModel):
    biometric_user_id: uuid.UUID
    employee_pin: str
    employee_name: str
    numero_trabajador: Optional[str] = None
    fecha_alta: Optional[date] = None
    antiguedad_anios: int
    antiguedad_meses: int
    antiguedad_dias: int
    antiguedad_texto: str
    dias_totales_derecho: int
    dias_disfrutados: int
    dias_pendientes: int
    saldo_disponible: int
    proximo_aniversario: Optional[date] = None
    dias_hasta_aniversario: Optional[int] = None
    salario_diario: Optional[Decimal] = None
    prima_vacacional_estimada: Optional[Decimal] = None
    turno_nombre: Optional[str] = None
    dias_laborales_semana: List[int] = Field(default_factory=lambda: [1, 2, 3, 4, 5])
    is_active: bool = True

    model_config = ConfigDict(from_attributes=True)


class EmployeeVacationLedgerResponse(BaseModel):
    biometric_user_id: uuid.UUID
    employee_pin: str
    employee_name: str
    numero_trabajador: Optional[str] = None
    fecha_alta: Optional[date] = None
    antiguedad_anios: int
    antiguedad_meses: int
    antiguedad_dias: int
    antiguedad_texto: str
    dias_totales_derecho: int
    dias_disfrutados: int
    dias_pendientes: int
    saldo_disponible: int
    proximo_aniversario: Optional[date] = None
    dias_hasta_aniversario: Optional[int] = None
    salario_diario: Optional[Decimal] = None
    prima_vacacional_estimada: Optional[Decimal] = None
    turno_nombre: Optional[str] = None
    dias_laborales_semana: List[int]
    periodos: List[VacationPeriodLedger]
    historial_vacaciones: List[Dict[str, Any]]

    model_config = ConfigDict(from_attributes=True)


class CompanyVacationsSummary(BaseModel):
    total_colaboradores_activos: int
    total_dias_disponibles_plantilla: int
    total_dias_disfrutados_anio: int
    colaboradores_vacaciones_hoy: int
    solicitudes_pendientes: int
    colaboradores_proximo_aniversario: int


class VacationRequestCreate(BaseModel):
    biometric_user_id: uuid.UUID
    fecha_inicio: date
    fecha_fin: date
    motivo: str = "Vacaciones"
    observaciones: Optional[str] = None


class VacationInitialBalanceItem(BaseModel):
    pin: Optional[str] = None
    numero_trabajador: Optional[str] = None
    dias_saldo_restante: Decimal
    dias_disfrutados_previos: Optional[Decimal] = None
    fecha_corte: Optional[date] = None
    observaciones: Optional[str] = None


class VacationImportRequest(BaseModel):
    items: List[VacationInitialBalanceItem]
    fecha_corte_default: Optional[date] = None


class VacationImportResultItem(BaseModel):
    pin: str
    employee_name: Optional[str] = None
    success: bool
    dias_saldo_asignado: Optional[Decimal] = None
    dias_disfrutados_historicos: Optional[Decimal] = None
    mensaje: str


class VacationImportResponse(BaseModel):
    total_procesados: int
    actualizados: int
    errores: int
    detalles: List[VacationImportResultItem]
