import { apiClient } from './client';
import type { OvertimeAuthorization } from '@/types';

export async function getOvertimeList(params?: {
  status?: string;
  user_id?: string;
  fecha_inicio?: string;
  fecha_fin?: string;
}): Promise<OvertimeAuthorization[]> {
  const queryParams = new URLSearchParams();
  if (params?.status) queryParams.append('status', params.status);
  if (params?.user_id) queryParams.append('user_id', params.user_id);
  if (params?.fecha_inicio) queryParams.append('fecha_inicio', params.fecha_inicio);
  if (params?.fecha_fin) queryParams.append('fecha_fin', params.fecha_fin);
  const queryStr = queryParams.toString() ? `?${queryParams.toString()}` : '';

  return await apiClient<OvertimeAuthorization[]>(`/overtime${queryStr}`);
}

export async function authorizeOvertime(
  id: string,
  data: {
    horas_autorizadas: number;
    tipo: 'doble' | 'triple';
    motivo?: string;
    action: 'aprobar' | 'rechazar';
  }
): Promise<OvertimeAuthorization> {
  return await apiClient<OvertimeAuthorization>(`/overtime/${id}/authorize`, {
    method: 'PUT',
    body: JSON.stringify(data),
  });
}

export async function createManualOvertime(data: {
  biometric_user_id: string;
  fecha: string; // YYYY-MM-DD
  horas: number;
  tipo?: 'auto' | 'doble' | 'triple';
  status?: 'aprobado' | 'pendiente';
  motivo?: string;
}): Promise<OvertimeAuthorization> {
  return await apiClient<OvertimeAuthorization>('/overtime', {
    method: 'POST',
    body: JSON.stringify(data),
  });
}

export async function deleteOvertime(id: string): Promise<{ success: boolean; message: string }> {
  return await apiClient<{ success: boolean; message: string }>(`/overtime/${id}`, {
    method: 'DELETE',
  });
}
