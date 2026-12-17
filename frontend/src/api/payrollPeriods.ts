import { apiClient } from './client';
import type {
  PayrollPeriod,
  PayrollPeriodDetail,
} from '@/types';

export async function getPayrollPeriods(): Promise<PayrollPeriod[]> {
  return await apiClient<PayrollPeriod[]>('/payroll-periods');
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
