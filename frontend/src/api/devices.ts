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
