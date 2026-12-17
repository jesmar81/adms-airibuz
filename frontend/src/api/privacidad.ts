import { apiClient, apiDownloadBlob, triggerFileDownload } from './client';

export interface ConsentEstado {
  estado: 'sin_registro' | 'otorgado' | 'revocado';
  biometrico_reloj: boolean; huella_documentos: boolean;
  folio: string | null; fecha_firma: string | null; aviso_version: string | null; aviso_vigente: boolean;
}
export interface ConsentFila extends ConsentEstado { pin: string; nombre: string | null }
export interface ConsentResumen { aviso_version: string; total: number; otorgados: number; pendientes: number; trabajadores: ConsentFila[] }
export interface AvisoInfo { version: string; sha256: string; datos_faltantes: string[] }

export const getAvisoInfo = () => apiClient<AvisoInfo>('/privacidad/aviso');
export const getConsentEstado = () => apiClient<ConsentResumen>('/privacidad/estado');
export const registrarConsentimiento = (body: {
  pin: string; tipo: 'otorgado'; fecha_firma: string; observaciones?: string;
}) => apiClient<{ ok: boolean; folio: string; huellas_borradas: number }>('/privacidad/consentimientos', { method: 'POST', body: JSON.stringify(body) });

export async function descargarAviso() {
  triggerFileDownload(await apiDownloadBlob('/privacidad/aviso.pdf'), 'aviso_privacidad.pdf');
}
/** Aviso + formato de consentimiento. Sin PIN: todos los que no tienen consentimiento vigente. */
export async function descargarFormatos(pins?: string[]) {
  const q = new URLSearchParams();
  (pins || []).forEach(p => q.append('pin', p));
  const blob = await apiDownloadBlob(`/privacidad/formatos.pdf${q.toString() ? '?' + q : ''}`);
  triggerFileDownload(blob, pins?.length === 1 ? `consentimiento_${pins[0]}.pdf` : 'consentimientos_pendientes.pdf');
}
