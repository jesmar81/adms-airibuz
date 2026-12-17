import { apiClient } from './client';

export interface SystemAlert {
  id: string; tipo: string; nivel: 'alta' | 'media'; titulo: string; detalle: string | null;
  abierta_at: string; cerrada_at: string | null;
}
export const getAlertas = () => apiClient<{ correo_configurado: boolean; alertas: SystemAlert[] }>('/alertas');
export const probarCorreoAlertas = () => apiClient<{ ok: boolean }>('/alertas/probar-correo', { method: 'POST' });
