import { apiClient } from './client';
import type {
  CompanyVacationsSummary,
  EmployeeVacationSummaryItem,
  EmployeeVacationLedgerResponse,
  IncidentDaysCalculationResponse,
  VacationRequestCreate,
} from '../types';

export async function getVacationsSummary(): Promise<CompanyVacationsSummary> {
  return apiClient<CompanyVacationsSummary>('/vacations/summary');
}

export async function getEmployeesVacations(): Promise<EmployeeVacationSummaryItem[]> {
  return apiClient<EmployeeVacationSummaryItem[]>('/vacations/employees');
}

export async function getEmployeeVacationKardex(userId: string): Promise<EmployeeVacationLedgerResponse> {
  return apiClient<EmployeeVacationLedgerResponse>(`/vacations/employees/${userId}`);
}

export async function simulateVacation(payload: VacationRequestCreate): Promise<IncidentDaysCalculationResponse> {
  return apiClient<IncidentDaysCalculationResponse>('/vacations/simulate', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export async function createVacationRequest(payload: VacationRequestCreate): Promise<{
  message: string;
  incident_id: string;
  dias_descontados: number;
  dias_descanso: number;
  dias_festivos: number;
  saldo_restante: number;
}> {
  return apiClient<{
    message: string;
    incident_id: string;
    dias_descontados: number;
    dias_descanso: number;
    dias_festivos: number;
    saldo_restante: number;
  }>('/vacations/request', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export async function downloadVacationImportTemplate(): Promise<Blob> {
  const token = localStorage.getItem('token');
  const res = await fetch('/api/v1/vacations/import/template', {
    headers: token ? { Authorization: `Bearer ${token}` } : {},
  });
  if (!res.ok) throw new Error('Error al descargar plantilla de saldos de vacaciones');
  return await res.blob();
}

export async function importVacationBalances(
  payload: import('../types').VacationImportRequest
): Promise<import('../types').VacationImportResponse> {
  return apiClient<import('../types').VacationImportResponse>('/vacations/import', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}
