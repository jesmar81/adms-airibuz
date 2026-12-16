import { apiClient } from './client';

export type LiveEstado =
  | 'no_ha_llegado'
  | 'no_ha_regresado'
  | 'checada_faltante'
  | 'sin_salida'
  | 'no_se_presento'
  | 'regreso_tarde'
  | 'retardo'
  | 'en_pausa'
  | 'trabajando'
  | 'por_llegar'
  | 'salio';

export interface LivePausa {
  tipo: 'comida' | 'descanso' | string;
  salida: string | null;
  regreso: string | null;
  permitidos: number;
  minutos: number | null;
  exceso: number;
  debe_regresar?: string;
  /** Ya hay una solicitud "Terminar jornada" esperando aprobación. */
  fin_jornada_por_aprobar?: boolean;
}

export interface LiveChecada {
  id: string | null;
  hora: string;
  tipo: number | null;
  tipo_nombre: string;
  definida: boolean;
  ignorada: boolean;
}

export interface LiveTrabajador {
  biometric_user_id: string;
  pin: string;
  nombre: string;
  fecha: string;
  estado: LiveEstado;
  entrada_programada: string;
  salida_programada: string;
  tolerancia_minutos: number;
  entrada: string | null;
  salida: string | null;
  minutos_retardo: number;
  minutos_sin_llegar: number;
  pausa_actual: LivePausa | null;
  pausas: LivePausa[];
  faltantes: string[];
  checadas: LiveChecada[];
}

export interface LiveStatus {
  ahora: string;
  fecha: string;
  festivo: string | null;
  resumen: Record<string, number>;
  trabajadores: LiveTrabajador[];
}

export const getLiveStatus = () => apiClient<LiveStatus>('/attendances/en-vivo');

/** Tipos de checada (columna status del registro). */
export const TIPOS_CHECADA: { value: number; label: string }[] = [
  { value: 0, label: 'Entrada' },
  { value: 2, label: 'Salida a comer' },
  { value: 3, label: 'Regreso de comer' },
  { value: 6, label: 'Salida a descanso' },
  { value: 7, label: 'Regreso de descanso' },
  { value: 1, label: 'Salida' },
];

/** "comida:regreso" -> { label: "Regreso de comer", tipo: 3 } */
export function faltanteInfo(f: string): { label: string; tipo: number } {
  if (f === 'entrada') return { label: 'Entrada', tipo: 0 };
  if (f === 'salida') return { label: 'Salida', tipo: 1 };
  const [pausa, cual] = f.split(':');
  if (pausa === 'comida') return cual === 'salida' ? { label: 'Salida a comer', tipo: 2 } : { label: 'Regreso de comer', tipo: 3 };
  return cual === 'salida' ? { label: 'Salida a descanso', tipo: 6 } : { label: 'Regreso de descanso', tipo: 7 };
}

export interface Adjustment {
  id: string;
  tipo_ajuste: 'agregar' | 'editar' | 'desactivar';
  attendance_log_id: string | null;
  pin: string;
  fecha_hora_ajuste: string;
  sentido: number;
  motivo: string;
  con_goce_sueldo?: boolean;
  status: 'pendiente' | 'aprobado' | 'rechazado';
  fecha_solicitud: string;
  motivo_rechazo?: string | null;
}

export const createAdjustment = (p: {
  tipo_ajuste: 'agregar' | 'editar' | 'desactivar';
  attendance_log_id?: string | null;
  pin: string;
  fecha_hora_ajuste: string;
  sentido: number;
  motivo: string;
  con_goce_sueldo?: boolean;
}) => apiClient<Adjustment>('/attendance-adjustments', { method: 'POST', body: JSON.stringify(p) });

export const listAdjustments = (status = 'pendiente') =>
  apiClient<Adjustment[]>(`/attendance-adjustments?status=${status}&limit=100`);

export const approveAdjustment = (id: string) =>
  apiClient<Adjustment>(`/attendance-adjustments/${id}/approve`, { method: 'POST' });

export const rejectAdjustment = (id: string, motivo_rechazo: string) =>
  apiClient<Adjustment>(`/attendance-adjustments/${id}/reject`, { method: 'POST', body: JSON.stringify({ motivo_rechazo }) });
