import { apiClient } from './client';
import type {
  PayrollPeriod,
  PayrollPeriodDetail,
} from '@/types';

/** Periodos de un año (por omisión el actual). */
export async function getPayrollPeriods(anio?: number): Promise<PayrollPeriod[]> {
  return await apiClient<PayrollPeriod[]>(`/payroll-periods${anio ? `?anio=${anio}` : ''}`);
}

export interface PeriodYear { anio: number; total: number; sin_cerrar: number }
/** Años con periodos, para el selector (incluye siempre el año en curso). */
export async function getPayrollPeriodYears(): Promise<PeriodYear[]> {
  return await apiClient<PeriodYear[]>('/payroll-periods/anios');
}

/** Periodo que contiene la fecha (YYYY-MM-DD), de cualquier año; null si no existe. */
export async function getPayrollPeriodForDate(fecha: string): Promise<PayrollPeriod | null> {
  return await apiClient<PayrollPeriod | null>(`/payroll-periods/por-fecha?fecha=${fecha}`);
}

/** Crea el periodo semanal que contiene `fecha` (YYYY-MM-DD), alineado al día de inicio configurado. */
export async function createWeeklyPeriod(fecha?: string): Promise<PayrollPeriod> {
  const q = fecha ? `?fecha=${encodeURIComponent(fecha)}` : '';
  return await apiClient<PayrollPeriod>(`/payroll-periods/semana${q}`, { method: 'POST' });
}

export async function getPayrollPeriodDetail(periodId: string): Promise<PayrollPeriodDetail> {
  return await apiClient<PayrollPeriodDetail>(`/payroll-periods/${periodId}`);
}

/** Publica la semana: versión para revisión y firma del trabajador; abre el plazo de reclamaciones. */
export async function publishPayrollPeriod(periodId: string): Promise<PayrollPeriod> {
  return await apiClient<PayrollPeriod>(`/payroll-periods/${periodId}/publicar`, { method: 'PUT' });
}

/** Extiende el plazo de reclamaciones (solo administrador). `hasta` = último día para reclamar. */
export async function extendClaimWindow(periodId: string, hasta: string, motivo: string): Promise<PayrollPeriod> {
  return await apiClient<PayrollPeriod>(`/payroll-periods/${periodId}/plazo`, { method: 'PUT', body: JSON.stringify({ hasta, motivo }) });
}

/** Cierre definitivo (normalmente automático al vencer el plazo de reclamaciones). */
export async function closePayrollPeriod(periodId: string): Promise<PayrollPeriod> {
  return await apiClient<PayrollPeriod>(`/payroll-periods/${periodId}/close`, {
    method: 'PUT',
  });
}

export async function reopenPayrollPeriod(periodId: string, motivo: string): Promise<PayrollPeriod> {
  return await apiClient<PayrollPeriod>(`/payroll-periods/${periodId}/reopen`, {
    method: 'PUT',
    body: JSON.stringify({ motivo }),
  });
}

export async function deletePayrollPeriod(periodId: string): Promise<{ success: boolean; message: string }> {
  return await apiClient<{ success: boolean; message: string }>(`/payroll-periods/${periodId}`, {
    method: 'DELETE',
  });
}
