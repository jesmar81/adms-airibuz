import { apiClient } from './client';
import {
  IncidentCatalogItem,
  EmployeeIncident,
  EmployeeIncidentCreate,
} from '../types';

export interface ListIncidentsParams {
  biometric_user_id?: string;
  employee_pin?: string;
  tipo_incidencia?: string;
  fecha_inicio?: string;
  fecha_fin?: string;
  status?: string;
  solo_incapacidades?: boolean;
}

export async function getIncidentCatalog(): Promise<IncidentCatalogItem[]> {
  return apiClient<IncidentCatalogItem[]>('/incidents/catalog');
}

export async function getIncidents(params: ListIncidentsParams = {}): Promise<EmployeeIncident[]> {
  const query = new URLSearchParams();
  if (params.biometric_user_id) query.set('biometric_user_id', params.biometric_user_id);
  if (params.employee_pin) query.set('employee_pin', params.employee_pin);
  if (params.tipo_incidencia) query.set('tipo_incidencia', params.tipo_incidencia);
  if (params.fecha_inicio) query.set('fecha_inicio', params.fecha_inicio);
  if (params.fecha_fin) query.set('fecha_fin', params.fecha_fin);
  if (params.status) query.set('status', params.status);
  if (params.solo_incapacidades) query.set('solo_incapacidades', 'true');

  const queryString = query.toString();
  return apiClient<EmployeeIncident[]>(`/incidents${queryString ? `?${queryString}` : ''}`);
}

export async function createIncident(payload: EmployeeIncidentCreate): Promise<EmployeeIncident> {
  return apiClient<EmployeeIncident>('/incidents', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export async function updateIncident(
  incidentId: string,
  payload: Partial<EmployeeIncidentCreate>
): Promise<EmployeeIncident> {
  return apiClient<EmployeeIncident>(`/incidents/${incidentId}`, {
    method: 'PUT',
    body: JSON.stringify(payload),
  });
}

export async function deleteIncident(incidentId: string): Promise<{ success: boolean; message: string }> {
  return apiClient<{ success: boolean; message: string }>(`/incidents/${incidentId}`, {
    method: 'DELETE',
  });
}

export async function calculateIncidentDays(
  biometricUserId: string,
  fechaInicio: string,
  fechaFin: string,
  tipoIncidencia: string = 'vacaciones'
): Promise<import('../types').IncidentDaysCalculationResponse> {
  const query = new URLSearchParams({
    biometric_user_id: biometricUserId,
    fecha_inicio: fechaInicio,
    fecha_fin: fechaFin,
    tipo_incidencia: tipoIncidencia,
  });
  return apiClient<import('../types').IncidentDaysCalculationResponse>(`/incidents/calculate-days?${query.toString()}`);
}
