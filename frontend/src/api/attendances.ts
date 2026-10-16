import { apiClient } from './client';
import type { AttendancePunch, DashboardMetrics } from '@/types';

export async function getAttendances(params?: {
  start_date?: string;
  end_date?: string;
  pin?: string;
  device_id?: string;
  page?: number;
  limit?: number;
}): Promise<{ total: number; items: AttendancePunch[] }> {
  try {
    const query = new URLSearchParams();
    if (params?.pin) query.set('pin', params.pin);
    if (params?.device_id) query.set('device_id', params.device_id);
    if (params?.start_date) query.set('start_date', params.start_date);
    if (params?.end_date) query.set('end_date', params.end_date);
    if (params?.page) query.set('page', params.page.toString());
    if (params?.limit) query.set('limit', params.limit.toString());
    return await apiClient<{ total: number; items: AttendancePunch[] }>(`/attendances?${query.toString()}`);
  } catch {
    return {
      total: 0,
      items: [],
    };
  }
}

export async function getDashboardMetrics(): Promise<DashboardMetrics> {
  try {
    return await apiClient<DashboardMetrics>('/reports/metrics');
  } catch {
    return {
      totalPunchesToday: 0,
      punctualityRate: 100,
      latePunchesToday: 0,
      absencesToday: 0,
      activeDevicesCount: 0,
      totalDevicesCount: 0,
      activeEmployeesCount: 0,
      hourlyPunches: [],
    };
  }
}

export async function createManualPunch(payload: {
  pin: string;
  punch_time: string;
  status: number;
  manual_reason: string;
}): Promise<{ success: boolean; message: string; id: string }> {
  return await apiClient<{ success: boolean; message: string; id: string }>('/attendances/manual', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export async function updateManualPunch(
  punchId: string,
  payload: {
    punch_time?: string;
    status?: number;
    manual_reason: string;
  }
): Promise<{ success: boolean; message: string }> {
  return await apiClient<{ success: boolean; message: string }>(`/attendances/${punchId}`, {
    method: 'PUT',
    body: JSON.stringify(payload),
  });
}

export async function deletePunch(punchId: string): Promise<{ success: boolean; message: string }> {
  return await apiClient<{ success: boolean; message: string }>(`/attendances/${punchId}`, {
    method: 'DELETE',
  });
}

