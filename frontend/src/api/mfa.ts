import { apiClient } from './client';
import type { AuthUser } from '@/types';

export interface MfaEstado { activo: boolean; requerido: boolean; activado_at: string | null; codigos_recuperacion_restantes: number }
export interface MfaInicio { semilla: string; uri: string; qr_svg: string; emisor: string; cuenta: string }

export const getMfaEstado = () => apiClient<MfaEstado>('/auth/2fa');
export const iniciarMfa = (password: string, codigo?: string) =>
  apiClient<MfaInicio>('/auth/2fa/iniciar', { method: 'POST', body: JSON.stringify({ password, codigo }) });
export const activarMfa = (codigo: string) =>
  apiClient<{ codigos_recuperacion: string[]; sesion: { access_token: string; user: AuthUser } }>('/auth/2fa/activar', { method: 'POST', body: JSON.stringify({ codigo }) });
export const regenerarRecuperacion = (codigo: string) =>
  apiClient<{ codigos_recuperacion: string[] }>('/auth/2fa/recuperacion', { method: 'POST', body: JSON.stringify({ codigo }) });
export const restablecerMfaUsuario = (userId: string) =>
  apiClient<{ success: boolean; message: string }>(`/security/users/${userId}/2fa/restablecer`, { method: 'POST' });
