import { apiClient } from './client';

export interface DaySchedule {
  dia_semana: number;
  hora_entrada: string;
  hora_salida: string;
  hora_inicio_comida?: string | null;
  hora_fin_comida?: string | null;
  minutos_comida: number;
  comida_descontable: boolean;
  hora_inicio_descanso?: string | null;
  hora_fin_descanso?: string | null;
  minutos_descanso: number;
  descanso_descontable: boolean;
}

export interface Hallazgo {
  nivel: 'error' | 'advertencia' | 'info';
  codigo: string;
  mensaje: string;
  dia_semana?: number | null;
}

export interface WeekLimits {
  semana_inicio: string;
  semana_fin: string;
  jornada_ordinaria_max_minutos: number;
  jornada_ordinaria_max_horas: number;
  extra_dobles_max_minutos: number;
  extra_dobles_max_horas: number;
  extra_diaria_max_minutos: number;
  extra_dias_max: number;
  triples_max_minutos: number | null;
  jornada_total_diaria_max_minutos: number | null;
  cruza_cambio_de_tope: boolean;
}

export interface WeekValidation {
  limites: WeekLimits;
  efectivo_semanal_minutos: number;
  holgura_minutos: number;
  cumple: boolean;
  hallazgos: Hallazgo[];
}

export interface ComplianceReport {
  dia_inicio_semana: number;
  efectivo_semanal_minutos: number;
  dias: {
    dia_semana: number;
    dia: string;
    tipo_jornada: 'diurna' | 'nocturna' | 'mixta';
    bruto_minutos: number;
    descansos_descontables_minutos: number;
    efectivo_minutos: number;
    jornada_diaria_legal_minutos: number;
  }[];
  semana_actual: WeekValidation;
  proyeccion: {
    anio: number;
    tope_semanal_horas: number;
    tope_extra_dobles_horas: number;
    cumple: boolean;
    semana_normal: WeekValidation;
    semana_de_cambio_de_anio: WeekValidation;
  }[];
  primera_semana_que_no_cumple: {
    semana_inicio: string;
    semana_fin: string;
    tope_minutos: number;
    programado_minutos: number;
    excede_minutos: number;
  } | null;
}

export interface AssignmentCompliance {
  pin: string;
  numero_trabajador?: string | null;
  nombre?: string | null;
  turno_id: string;
  turno: string;
  asignado_desde: string;
  asignado_hasta?: string | null;
  efectivo_semanal_minutos: number;
  incumple_desde: ComplianceReport['primera_semana_que_no_cumple'];
}

export const getShiftDays = (shiftId: string) => apiClient<DaySchedule[]>(`/shifts/${shiftId}/days`);

export const putShiftDays = (shiftId: string, dias: DaySchedule[], forzar = false) =>
  apiClient<{ dias: DaySchedule[]; cumplimiento: ComplianceReport }>(`/shifts/${shiftId}/days`, {
    method: 'PUT',
    body: JSON.stringify({ dias, forzar }),
  });

export const getShiftCompliance = (shiftId: string) => apiClient<ComplianceReport>(`/shifts/${shiftId}/compliance`);

export const previewCompliance = (dias: DaySchedule[]) =>
  apiClient<ComplianceReport>('/shifts/compliance/preview', { method: 'POST', body: JSON.stringify({ dias }) });

export const getAssignmentsCompliance = () =>
  apiClient<{ dia_inicio_semana: number; asignaciones: AssignmentCompliance[]; con_incumplimiento: number }>(
    '/labor/assignments-compliance'
  );

export const getLaborLimits = () =>
  apiClient<{
    dia_inicio_semana: number;
    semana: WeekLimits;
    calendario: { anio: number; jornada_ordinaria_max_horas: number; extra_dobles_max_horas: number; semana_del_1_de_enero: WeekLimits }[];
    fundamento: string;
  }>('/labor/limits');

export const getWeekStart = () => apiClient<{ dia_inicio_semana: number }>('/settings/payroll-week-start');
export const putWeekStart = (dia_inicio_semana: number) =>
  apiClient<{ dia_inicio_semana: number }>('/settings/payroll-week-start', {
    method: 'PUT',
    body: JSON.stringify({ dia_inicio_semana }),
  });

export const DIAS = ['', 'Lunes', 'Martes', 'Miércoles', 'Jueves', 'Viernes', 'Sábado', 'Domingo'];

/** Minutos enteros → "h:mm" (sin redondeos en flotante). */
export function hm(minutes: number | null | undefined): string {
  if (minutes === null || minutes === undefined) return '—';
  const neg = minutes < 0;
  const m = Math.abs(Math.trunc(minutes));
  return `${neg ? '-' : ''}${Math.floor(m / 60)}:${String(m % 60).padStart(2, '0')}`;
}
