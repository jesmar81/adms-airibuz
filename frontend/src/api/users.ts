import { apiClient } from './client';
import type { BiometricUser } from '@/types';

export async function getUsers(params?: { search?: string; device_id?: string }): Promise<{ total: number; items: BiometricUser[] }> {
  try {
    const query = new URLSearchParams();
    if (params?.search) query.set('search', params.search);
    if (params?.device_id) query.set('device_id', params.device_id);
    return await apiClient<{ total: number; items: BiometricUser[] }>(`/users?${query.toString()}`);
  } catch {
    return {
      total: 0,
      items: [],
    };
  }
}

export async function createUser(data: Partial<BiometricUser> & {
  pin: string;
  device_id: string;
}): Promise<BiometricUser> {
  return await apiClient<BiometricUser>('/users', {
    method: 'POST',
    body: JSON.stringify(data),
  });
}

export async function updateUser(userId: string, data: Partial<BiometricUser>): Promise<BiometricUser> {
  return await apiClient<BiometricUser>(`/users/${userId}`, {
    method: 'PATCH',
    body: JSON.stringify(data),
  });
}

export async function syncUsersFromTerminal(deviceId: string): Promise<{ success: boolean; message: string }> {
  return await apiClient(`/users/sync-from-terminal/${deviceId}`, {
    method: 'POST',
  });
}

export async function deleteUser(pin: string): Promise<{ success: boolean }> {
  return await apiClient<{ success: boolean }>(`/users/${pin}`, {
    method: 'DELETE',
  });
}

export async function enrollFingerprint(
  pin: string,
  deviceId: string,
  fid: number
): Promise<{ success: boolean; message: string }> {
  return await apiClient<{ success: boolean; message: string }>(`/users/${pin}/enroll-fingerprint`, {
    method: 'POST',
    body: JSON.stringify({
      device_id: deviceId,
      fid,
      retry: 3,
      overwrite: 1,
    }),
  });
}

export async function downloadUserImportTemplate(): Promise<Blob> {
  const token = localStorage.getItem('token');
  const res = await fetch('/api/v1/users/import/template', {
    headers: token ? { Authorization: `Bearer ${token}` } : {},
  });
  if (!res.ok) throw new Error('Error al descargar plantilla de trabajadores');
  return await res.blob();
}

export async function importUsers(data: import('@/types').UserImportRequest): Promise<import('@/types').UserImportResponse> {
  return await apiClient<import('@/types').UserImportResponse>('/users/import', {
    method: 'POST',
    body: JSON.stringify(data),
  });
}
