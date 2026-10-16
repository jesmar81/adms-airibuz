import { apiClient } from './client';
import type { Holiday } from '@/types';

export async function getHolidays(year?: number, tipo?: string): Promise<Holiday[]> {
  const params = new URLSearchParams();
  if (year) params.append('year', year.toString());
  if (tipo) params.append('tipo', tipo);
  const queryStr = params.toString() ? `?${params.toString()}` : '';
  return await apiClient<Holiday[]>(`/holidays${queryStr}`);
}

export async function createHoliday(data: Omit<Holiday, 'id' | 'created_at' | 'updated_at'>): Promise<Holiday> {
  return await apiClient<Holiday>('/holidays', {
    method: 'POST',
    body: JSON.stringify(data),
  });
}

export async function updateHoliday(id: string, data: Partial<Holiday>): Promise<Holiday> {
  return await apiClient<Holiday>(`/holidays/${id}`, {
    method: 'PUT',
    body: JSON.stringify(data),
  });
}

export async function deleteHoliday(id: string): Promise<{ message: string }> {
  return await apiClient<{ message: string }>(`/holidays/${id}`, {
    method: 'DELETE',
  });
}

export async function seedMexicanHolidays(year: number): Promise<Holiday[]> {
  return await apiClient<Holiday[]>(`/holidays/seed-year/${year}`, {
    method: 'POST',
  });
}
