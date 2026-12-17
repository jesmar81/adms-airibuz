import { apiClient } from './client';
import type { Device, DeviceCommand } from '@/types';

export async function getDevices(): Promise<Device[]> {
  try {
    return await apiClient<Device[]>('/devices');
  } catch {
    return [];
  }
}

export async function updateDevice(id: string, data: { alias?: string; timezone?: string; ip_permitida?: string }): Promise<Device> {
  return await apiClient<Device>(`/devices/${id}`, {
    method: 'PATCH',
    body: JSON.stringify(data),
  });
}

export async function sendDeviceCommand(deviceId: string, commandType: string, customParams?: string): Promise<DeviceCommand> {
  return await apiClient<DeviceCommand>(`/devices/${deviceId}/commands`, {
    method: 'POST',
    body: JSON.stringify({ command_type: commandType, custom_params: customParams }),
  });
}

export async function getDeviceCommands(deviceId: string): Promise<DeviceCommand[]> {
  try {
    return await apiClient<DeviceCommand[]>(`/devices/${deviceId}/commands`);
  } catch {
    return [];
  }
}

export async function authorizeDevice(deviceId: string): Promise<Device> {
  return await apiClient<Device>(`/devices/${deviceId}/authorize`, {
    method: 'POST',
  });
}

export async function blockDevice(deviceId: string, reason?: string): Promise<Device> {
  return await apiClient<Device>(`/devices/${deviceId}/block`, {
    method: 'POST',
    body: JSON.stringify({ reason: reason || 'Bloqueado por el administrador' }),
  });
}

export async function unblockDevice(deviceId: string): Promise<Device> {
  return await apiClient<Device>(`/devices/${deviceId}/unblock`, {
    method: 'POST',
  });
}

export interface RecoverStatus { ordenes: number; contestadas: number; checadas_en_rango: number; nuevas: number }
/** Pide al reloj que vuelva a subir las checadas del rango (las repetidas se descartan solas). */
export async function recoverPunches(deviceId: string, desde: string, hasta: string): Promise<{ ordenes: number; pedido_at: string; mensaje: string }> {
  return await apiClient(`/devices/${deviceId}/recuperar-checadas`, { method: 'POST', body: JSON.stringify({ desde, hasta }) });
}
export async function recoverPunchesStatus(deviceId: string, desde: string, hasta: string, pedidoAt: string): Promise<RecoverStatus> {
  const q = new URLSearchParams({ desde, hasta, pedido_at: pedidoAt });
  return await apiClient(`/devices/${deviceId}/recuperar-checadas/estado?${q}`);
}
