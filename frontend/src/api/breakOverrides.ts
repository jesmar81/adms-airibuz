import { apiClient } from './client';
import type { BreakScheduleOverride } from '@/types';

export interface BreakOverrideFilters {
  fecha?: string;
  status?: string;
  tipo?: string;
  user_id?: string;
  shift_id?: string;
}

export async function getBreakOverrides(filters?: BreakOverrideFilters): Promise<BreakScheduleOverride[]> {
  try {
    const params = new URLSearchParams();
    if (filters?.fecha) params.append('fecha', filters.fecha);
    if (filters?.status) params.append('status', filters.status);
    if (filters?.tipo) params.append('tipo', filters.tipo);
    if (filters?.user_id) params.append('user_id', filters.user_id);
    if (filters?.shift_id) params.append('shift_id', filters.shift_id);

    const qs = params.toString();
    const endpoint = qs ? `/break-overrides?${qs}` : '/break-overrides';
    return await apiClient<BreakScheduleOverride[]>(endpoint);
  } catch {
    return [];
  }
}

export async function createBreakOverride(
  data: Omit<BreakScheduleOverride, 'id' | 'autorizado_por' | 'rol_autorizador' | 'created_at' | 'updated_at'>
): Promise<BreakScheduleOverride> {
  return await apiClient<BreakScheduleOverride>('/break-overrides', {
    method: 'POST',
    body: JSON.stringify(data),
  });
}

export async function updateBreakOverrideStatus(
  id: string,
  status: 'aprobado' | 'rechazado'
): Promise<BreakScheduleOverride> {
  return await apiClient<BreakScheduleOverride>(`/break-overrides/${id}/status`, {
    method: 'PUT',
    body: JSON.stringify({ status }),
  });
}

export async function deleteBreakOverride(id: string): Promise<{ success: boolean; message: string }> {
  return await apiClient<{ success: boolean; message: string }>(`/break-overrides/${id}`, {
    method: 'DELETE',
  });
}
