import { apiClient } from './client';
import type {
  PayrollPeriod,
  PayrollPeriodCreate,
  PayrollPeriodDetail,
} from '@/types';

export async function getPayrollPeriods(): Promise<PayrollPeriod[]> {
  return await apiClient<PayrollPeriod[]>('/payroll-periods');
}

export async function createPayrollPeriod(payload: PayrollPeriodCreate): Promise<PayrollPeriod> {
  return await apiClient<PayrollPeriod>('/payroll-periods', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export async function getPayrollPeriodDetail(periodId: string): Promise<PayrollPeriodDetail> {
  return await apiClient<PayrollPeriodDetail>(`/payroll-periods/${periodId}`);
}

export async function closePayrollPeriod(periodId: string): Promise<PayrollPeriod> {
  return await apiClient<PayrollPeriod>(`/payroll-periods/${periodId}/close`, {
    method: 'PUT',
  });
}

export async function reopenPayrollPeriod(periodId: string): Promise<PayrollPeriod> {
  return await apiClient<PayrollPeriod>(`/payroll-periods/${periodId}/reopen`, {
    method: 'PUT',
  });
}

export async function deletePayrollPeriod(periodId: string): Promise<{ success: boolean; message: string }> {
  return await apiClient<{ success: boolean; message: string }>(`/payroll-periods/${periodId}`, {
    method: 'DELETE',
  });
}

/**
 * Descarga archivos de layout con autenticación JWT incluida.
 */
async function downloadFileWithAuth(endpoint: string, defaultFilename: string): Promise<void> {
  const token = localStorage.getItem('adms_jwt_token');
  const headers = new Headers();
  if (token) {
    headers.set('Authorization', `Bearer ${token}`);
  }

  const res = await fetch(`/api/v1${endpoint}`, { credentials: 'omit', headers });
  if (!res.ok) {
    throw new Error(`Error ${res.status}: ${res.statusText}`);
  }

  // Obtener nombre del archivo desde header Content-Disposition si está disponible
  let filename = defaultFilename;
  const disposition = res.headers.get('content-disposition');
  if (disposition && disposition.includes('filename=')) {
    const match = disposition.match(/filename="?([^"]+)"?/);
    if (match && match[1]) {
      filename = match[1];
    }
  }

  const blob = await res.blob();
  const url = window.URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  window.URL.revokeObjectURL(url);
  document.body.removeChild(a);
}

export async function downloadContpaqiLayout(periodId: string): Promise<void> {
  await downloadFileWithAuth(`/payroll-periods/${periodId}/export/contpaqi`, 'CONTPAQi_incidencias.txt');
}

export async function downloadAspelNoiLayout(periodId: string): Promise<void> {
  await downloadFileWithAuth(`/payroll-periods/${periodId}/export/noi`, 'Aspel_NOI_movimientos.txt');
}

export async function downloadPrenominaExcel(periodId: string): Promise<void> {
  await downloadFileWithAuth(`/payroll-periods/${periodId}/export/excel`, 'PreNomina_consolidada.csv');
}

export async function downloadEmployeeAttendancePdf(periodId: string, pin: string): Promise<void> {
  await downloadFileWithAuth(`/payroll-periods/${periodId}/employee/${pin}/pdf`, `Tarjeta_Asistencia_${pin}.pdf`);
}

export async function downloadPayrollPeriodBatchPdf(periodId: string): Promise<void> {
  await downloadFileWithAuth(`/payroll-periods/${periodId}/export/pdf`, 'Expediente_Firmas_Lote.pdf');
}

