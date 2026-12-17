import { apiClient, apiDownloadBlob } from './client';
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

export type EnrollStage =
  | 'en_cola'
  | 'en_reloj'
  | 'aceptada_sin_plantilla'
  | 'aceptada'
  | 'verificada'
  | 'rechazada'
  | 'sin_respuesta';

export interface EnrollStatus {
  command_id: string;
  pin: string;
  fid: number;
  device_id: string;
  reloj: string | null;
  reloj_en_linea: boolean;
  etapa: EnrollStage;
  mensaje: string;
  codigo_reloj: number | null;
  creada_en: string;
  enviada_en: string | null;
  respondida_en: string | null;
  plantilla: { tamano_bytes: number; recibida_en: string } | null;
  verificacion: { checada_en: string } | null;
  alta_en_reloj?: boolean;
}

/** Encola el enrolamiento de UN dedo y devuelve su estado inicial (para seguirlo en vivo). */
export async function enrollFingerprint(pin: string, deviceId: string, fid: number): Promise<EnrollStatus> {
  return await apiClient<EnrollStatus>(`/users/${encodeURIComponent(pin)}/enroll-fingerprint`, {
    method: 'POST',
    body: JSON.stringify({ device_id: deviceId, fid, retry: 3, overwrite: 1 }),
  });
}

export const getEnrollStatus = (commandId: string) => apiClient<EnrollStatus>(`/users/enroll-commands/${commandId}`);

export interface DeviceFingerprints {
  device_id: string;
  fids: number[];
  plantillas: { fid: number; tamano_bytes: number; actualizada_en: string }[];
}

/** Dedos enrolados de la persona en cada reloj. */
export const getFingerprintsByDevice = (pin: string) =>
  apiClient<DeviceFingerprints[]>(`/users/${encodeURIComponent(pin)}/fingerprints`);

export async function downloadUserImportTemplate(incluirActuales = true): Promise<Blob> {
  return await apiDownloadBlob(`/users/import/template?incluir_actuales=${incluirActuales}`);
}

/** Lee el Excel en el servidor y devuelve las filas con su revisión (no guarda nada). */
export async function parseUserImportFile(
  file: File,
  mode: 'upsert' | 'create_only',
): Promise<{ rows: import('@/types').UserImportRow[]; preview: import('@/types').UserImportPreview }> {
  const fd = new FormData();
  fd.append('file', file);
  return await apiClient(`/users/import/parse?mode=${mode}`, { method: 'POST', body: fd });
}

/** Revisa filas (CSV o pegadas) sin guardar nada. */
export async function previewUserImport(data: import('@/types').UserImportRequest): Promise<import('@/types').UserImportPreview> {
  return await apiClient<import('@/types').UserImportPreview>('/users/import/preview', {
    method: 'POST',
    body: JSON.stringify(data),
  });
}

export async function importUsers(data: import('@/types').UserImportRequest): Promise<import('@/types').UserImportResponse> {
  return await apiClient<import('@/types').UserImportResponse>('/users/import', {
    method: 'POST',
    body: JSON.stringify(data),
  });
}
