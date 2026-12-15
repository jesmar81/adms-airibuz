import { apiClient } from './client';
import type {
  APIKey,
  APIKeyCreate,
  APIKeyCreated,
  RoleCatalog,
  SystemUser,
  SystemUserCreate,
  SystemUserUpdate,
} from '@/types';

export async function getRolesCatalog(): Promise<RoleCatalog> {
  return await apiClient<RoleCatalog>('/security/roles');
}

export async function getSystemUsers(params?: { search?: string; role?: string }): Promise<SystemUser[]> {
  const query = new URLSearchParams();
  if (params?.search) query.set('search', params.search);
  if (params?.role) query.set('role', params.role);
  const qStr = query.toString();
  return await apiClient<SystemUser[]>(`/security/users${qStr ? `?${qStr}` : ''}`);
}

export async function createSystemUser(data: SystemUserCreate): Promise<SystemUser> {
  return await apiClient<SystemUser>('/security/users', {
    method: 'POST',
    body: JSON.stringify(data),
  });
}

export async function updateSystemUser(userId: string, data: SystemUserUpdate): Promise<SystemUser> {
  return await apiClient<SystemUser>(`/security/users/${userId}`, {
    method: 'PATCH',
    body: JSON.stringify(data),
  });
}

export async function deleteSystemUser(userId: string): Promise<{ success: boolean; message: string }> {
  return await apiClient<{ success: boolean; message: string }>(`/security/users/${userId}`, {
    method: 'DELETE',
  });
}

export async function getApiKeys(): Promise<APIKey[]> {
  return await apiClient<APIKey[]>('/security/api-keys');
}

export async function createApiKey(data: APIKeyCreate): Promise<APIKeyCreated> {
  return await apiClient<APIKeyCreated>('/security/api-keys', {
    method: 'POST',
    body: JSON.stringify(data),
  });
}

export async function revokeApiKey(keyId: string): Promise<{ success: boolean; message: string }> {
  return await apiClient<{ success: boolean; message: string }>(`/security/api-keys/${keyId}`, {
    method: 'DELETE',
  });
}

export async function changePassword(payload: {
  current_password: string;
  new_password: string;
}): Promise<{ success: boolean; message: string }> {
  return await apiClient<{ success: boolean; message: string }>('/auth/change-password', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}
