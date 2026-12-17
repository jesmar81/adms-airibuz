import { apiClient, apiDownloadBlob, triggerFileDownload } from './client';

export interface IntegrityStatus {
  ultimo_evento: number;
  ultimo_hash: string | null;
  eventos_sin_sellar: number;
  sellos_emitidos: number;
  sellos_pendientes: number;
  ultimo_sello: { id: string; fecha: string; to_seq: number; status: string; tsa_url?: string | null; tsa_fecha?: string | null; last_error?: string | null } | null;
}

export interface Seal {
  id: string; fecha: string; desde_seq: number; hasta_seq: number; estatus: string; tsa?: string | null;
  tsa_fecha?: string | null; tsa_serie?: string | null; declaracion: string; digest: string; hash_cabeza: string;
  valido: boolean; errores: string[];
}

export interface VerifyResult {
  integra: boolean;
  eventos_verificados: number;
  ultimo_seq: number;
  ultimo_hash: string | null;
  checadas_alteradas: any[];
  checadas_borradas: any[];
  checadas_sin_bitacora: any[];
  sellos: { total: number; sellados: number; pendientes: number; sellos: Seal[] };
  errores: { codigo: string; mensaje: string; seq?: number | null }[];
  verificado_en: string;
}

export const getIntegrityStatus = () => apiClient<IntegrityStatus>('/integridad/estado');
export const verifyIntegrity = () => apiClient<VerifyResult>('/integridad/verificar');
export const listSeals = () => apiClient<VerifyResult['sellos']>('/integridad/sellos');
export const sealNow = () => apiClient<{ sello: string | null; mensaje?: string }>('/integridad/sellar', { method: 'POST' });

export async function downloadSealToken(id: string) {
  const blob = await apiDownloadBlob(`/integridad/sellos/${id}/token.tsr`);
  triggerFileDownload(blob, `sello_${id.slice(0, 8)}.tsr`);
}

export interface ExportCheck {
  encontrado: boolean;
  exportaciones: { id: string; desde: string; hasta: string; pin: string | null; formato: string; coincide: 'documento' | 'datos';
    generado_por: string; generado_en: string; bitacora_seq: number | null; bitacora_hash: string | null }[];
}
export const verifyExport = (sha256: string) =>
  apiClient<ExportCheck>(`/integridad/registro/verificar?sha256=${encodeURIComponent(sha256)}`);

export async function sha256File(file: File): Promise<string> {
  const buf = await crypto.subtle.digest('SHA-256', await file.arrayBuffer());
  return Array.from(new Uint8Array(buf)).map(b => b.toString(16).padStart(2, '0')).join('');
}

export async function downloadRegistry(desde: string, hasta: string, pin?: string, formato: 'csv' | 'json' | 'pdf' = 'pdf') {
  const q = new URLSearchParams({ desde, hasta, formato });
  if (pin) q.set('pin', pin);
  const blob = await apiDownloadBlob(`/integridad/registro?${q.toString()}`);
  triggerFileDownload(blob, `registro_jornada_${desde}_${hasta}${pin ? '_' + pin : ''}.${formato}`);
}
