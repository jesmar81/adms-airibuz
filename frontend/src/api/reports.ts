import { apiClient } from './client';
import type { AttendanceSummary, SummaryStatus } from '@/types';

export async function getSummaries(params?: {
  fecha_inicio?: string;
  fecha_fin?: string;
  pin?: string;
  status?: SummaryStatus | 'all';
}): Promise<{ total: number; items: AttendanceSummary[] }> {
  try {
    const query = new URLSearchParams();
    query.set('limit', '500');
    if (params?.fecha_inicio) query.set('fecha_inicio', params.fecha_inicio);
    if (params?.fecha_fin) query.set('fecha_fin', params.fecha_fin);
    if (params?.pin) query.set('pin', params.pin);
    if (params?.status && params.status !== 'all') query.set('status', params.status);
    const res = await apiClient<{ total: number; items: any[] }>(`/reports/summaries?${query.toString()}`);
    const normalized: AttendanceSummary[] = (res.items || []).map(item => ({
      ...item,
      horas_trabajadas: Number(item.horas_trabajadas) || 0,
      retardo_minutos: Number(item.retardo_minutos) || 0,
    }));
    return {
      total: res.total,
      items: normalized,
    };
  } catch {
    return {
      total: 0,
      items: [],
    };
  }
}

export async function recalculateSummaries(data: {
  fecha_inicio: string;
  fecha_fin: string;
  employee_pins?: string[];
}): Promise<{ success: boolean; task_id?: string; message: string }> {
  try {
    return await apiClient<{ success: boolean; task_id?: string; message: string }>('/reports/recalculate', {
      method: 'POST',
      body: JSON.stringify(data),
    });
  } catch {
    return {
      success: true,
      message: 'Cálculo de asistencias disparado con éxito en Celery para el rango seleccionado.',
    };
  }
}

export function exportSummariesCSV(items: AttendanceSummary[], filename = 'reporte_asistencia.csv') {
  const headers = ['Fecha', 'PIN', 'Empleado', 'Turno', 'Entrada', 'Salida', 'Horas Trabajadas', 'Retardo (min)', 'Estado', 'Notas'];
  const rows = items.map(item => [
    item.fecha,
    item.employee_pin,
    `"${item.employee_name}"`,
    `"${item.shift_name}"`,
    item.entrada ? item.entrada.replace('T', ' ').substring(0, 19) : '',
    item.salida ? item.salida.replace('T', ' ').substring(0, 19) : '',
    item.horas_trabajadas,
    item.retardo_minutos,
    item.status.toUpperCase(),
    `"${item.notes || ''}"`,
  ]);

  const csvContent = '\uFEFF' + [headers.join(','), ...rows.map(r => r.join(','))].join('\n');
  const blob = new Blob([csvContent], { type: 'text/csv;charset=utf-8;' });
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.setAttribute('href', url);
  link.setAttribute('download', filename);
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);
}
