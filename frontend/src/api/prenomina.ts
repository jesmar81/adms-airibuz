import { apiClient, apiDownloadBlob, triggerFileDownload } from './client';

export interface Pendiente { codigo: string; pin?: string | null; fecha?: string | null; mensaje: string; biometric_user_id?: string }

export interface PeriodValidation {
  puede_publicar: boolean;
  puede_cerrar: boolean;
  estatus: string;
  flujo_activo: boolean;
  registro_inicio: string;
  reclamaciones_pendientes: number;
  pendientes: Pendiente[];
  avisos?: Pendiente[];
  alertas_legales: { pin: string; fecha: string; alerta: string }[];
}

export interface PeriodVersion { version: number; sha256: string; empleados: number; creado_por: string; creado_en: string }

export interface Delivery {
  id: string; destino: string; version: number; evento: string; estatus: string; intentos: number;
  respuesta_http?: number | null; error?: string | null; siguiente_intento?: string | null; entregado_en?: string | null;
}

export type AckStatus = 'pendiente' | 'firmado_conforme' | 'firmado_con_observaciones' | 'se_nego_a_firmar';
export interface Acuse {
  pin: string; nombre?: string | null; folio: string; estatus: AckStatus; observaciones?: string | null;
  capturado_por?: string | null; capturado_en?: string | null; huella: string;
}

export interface WebhookEndpoint {
  id: string; nombre: string; url: string; eventos: string[]; activo: boolean; tiene_cabeceras: boolean;
}
export interface WebhookIn {
  nombre: string; url: string; secreto?: string; cabeceras?: Record<string, string> | null; eventos: string[]; activo: boolean;
}
export interface Concept {
  codigo: string; nombre: string; tipo: 'percepcion' | 'deduccion' | 'informativo'; unidad: string;
  clave_externa?: string | null; activo: boolean;
}

export const ACK_LABEL: Record<AckStatus, string> = {
  pendiente: 'Pendiente',
  firmado_conforme: 'Firmado conforme',
  firmado_con_observaciones: 'Firmado con observaciones',
  se_nego_a_firmar: 'Se negó a firmar',
};

export const getValidation = (id: string) => apiClient<PeriodValidation>(`/payroll-periods/${id}/validacion`);
export const getVersions = (id: string) => apiClient<PeriodVersion[]>(`/payroll-periods/${id}/versiones`);
export const getDeliveries = (id: string) => apiClient<Delivery[]>(`/payroll-periods/${id}/entregas`);
export const resend = (id: string) => apiClient<{ encoladas: number }>(`/payroll-periods/${id}/enviar`, { method: 'POST' });
export const getAcuses = (id: string, version?: number) =>
  apiClient<{ version: number; vigente: boolean; resumen: Record<AckStatus, number>; acuses: Acuse[] }>(
    `/payroll-periods/${id}/acuses${version ? `?version=${version}` : ''}`
  );
export const captureAcuse = (id: string, pin: string, status: AckStatus, observaciones?: string) =>
  apiClient(`/payroll-periods/${id}/acuses/${encodeURIComponent(pin)}`, {
    method: 'PUT',
    body: JSON.stringify({ status, observaciones }),
  });
export async function downloadAcuses(id: string, pins?: string[], version?: number) {
  const q = new URLSearchParams();
  (pins || []).forEach(p => q.append('pin', p));
  if (version) q.set('version', String(version));
  const blob = await apiDownloadBlob(`/payroll-periods/${id}/acuses.pdf?${q.toString()}`);
  triggerFileDownload(blob, `acuses_${pins && pins.length === 1 ? pins[0] : 'lote'}.pdf`);
}
export async function downloadVersionJson(id: string, evento: string, version?: number) {
  const blob = await apiDownloadBlob(`/payroll-periods/${id}/prenomina?evento=${evento}${version ? `&version=${version}` : ''}`);
  triggerFileDownload(blob, `${evento}_v${version ?? 'vigente'}.json`);
}
export const createWeeklyPeriod = (fecha?: string) =>
  apiClient<{ id: string }>(`/payroll-periods/semana${fecha ? `?fecha=${fecha}` : ''}`, { method: 'POST' });

export const listWebhooks = () => apiClient<WebhookEndpoint[]>('/integraciones/webhooks');
export const createWebhook = (p: WebhookIn) =>
  apiClient<WebhookEndpoint>('/integraciones/webhooks', { method: 'POST', body: JSON.stringify(p) });
export const updateWebhook = (id: string, p: WebhookIn) =>
  apiClient<WebhookEndpoint>(`/integraciones/webhooks/${id}`, { method: 'PUT', body: JSON.stringify(p) });
export const testWebhook = (id: string) =>
  apiClient<{ ok: boolean; http: number | null; respuesta: string }>(`/integraciones/webhooks/${id}/probar`, { method: 'POST' });

export const listConcepts = () => apiClient<Concept[]>('/prenomina/conceptos');
export const updateConcept = (codigo: string, p: Partial<Concept>) =>
  apiClient<Concept>(`/prenomina/conceptos/${codigo}`, { method: 'PUT', body: JSON.stringify(p) });

export interface CompanyData {
  empresa_nombre: string;
  empresa_rfc: string;
  empresa_registro_patronal: string;
  centro_trabajo: string;
  centro_domicilio: string;
  privacidad_responsable?: string;
  privacidad_correo?: string;
  privacidad_telefono?: string;
}
export const getCompany = () => apiClient<CompanyData>('/settings/empresa');
export const putCompany = (data: CompanyData) =>
  apiClient<CompanyData>('/settings/empresa', { method: 'PUT', body: JSON.stringify(data) });

// ------------------------------------------------------------------ flujo semanal y reclamaciones
export interface Flujo {
  activo: boolean; activado_por?: string | null; activado_at?: string | null; registro_inicio: string;
  puede_activar: boolean; dias_reclamacion: number; hora_cierre: string; tiene_secreto_correcciones: boolean;
}
export const getFlujo = () => apiClient<Flujo>('/prenomina/flujo');
export const putFlujo = (p: Partial<Pick<Flujo, 'activo' | 'dias_reclamacion' | 'hora_cierre'>>) =>
  apiClient<Flujo>('/prenomina/flujo', { method: 'PUT', body: JSON.stringify(p) });
export const putCorreccionesSecret = (secreto: string) =>
  apiClient<{ ok: boolean }>('/prenomina/flujo/secreto-correcciones', { method: 'PUT', body: JSON.stringify({ secreto }) });

export const getEmpleadosSecretStatus = () => apiClient<{ configurado: boolean }>('/empleados/secreto');
export const putEmpleadosSecret = (secreto: string) =>
  apiClient<{ ok: boolean }>('/empleados/secreto', { method: 'PUT', body: JSON.stringify({ secreto }) });

export type CorreccionEstatus = 'pendiente' | 'aprobada' | 'rechazada';
export interface Correccion {
  id: string; folio: string; origen: 'frappe' | 'presencial' | 'acuse'; pin: string; nombre?: string | null;
  fecha?: string | null; tipo: string; hora_propuesta?: string | null; sentido_propuesto?: string | null; motivo: string;
  solicitado_por?: string | null; solicitado_en: string; version: number; estatus: CorreccionEstatus;
  resuelto_por?: string | null; resuelto_en?: string | null; comentario?: string | null; capturado_por?: string | null;
}
export const ORIGEN_LABEL: Record<Correccion['origen'], string> = {
  frappe: 'Portal de nómina', presencial: 'En persona', acuse: 'Anotada en el acuse',
};
export const TIPO_RECLAMACION: Record<string, string> = {
  checada_faltante: 'Checada faltante', checada_incorrecta: 'Checada incorrecta', incidencia: 'Incidencia', otro: 'Otro',
};
export const listCorrecciones = (periodId: string) => apiClient<Correccion[]>(`/payroll-periods/${periodId}/correcciones`);
export const createCorreccion = (periodId: string, p: { pin: string; motivo: string; tipo?: string; fecha?: string | null; hora_propuesta?: string | null }) =>
  apiClient<Correccion>(`/payroll-periods/${periodId}/correcciones`, { method: 'POST', body: JSON.stringify(p) });
export const resolveCorreccion = (id: string, estatus: 'aprobada' | 'rechazada', comentario: string) =>
  apiClient<Correccion>(`/correcciones/${id}/resolver`, { method: 'PUT', body: JSON.stringify({ estatus, comentario }) });
