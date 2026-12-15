import { hm } from '@/lib/utils';
import React, { useState, useEffect } from 'react';
import {
  FileSpreadsheet,
  Download,
  CheckCircle2,
  AlertTriangle,
  UserX,
  Clock,
  Calendar,
  FileEdit,
  SlidersHorizontal,
} from 'lucide-react';
import { SummaryFilter } from '@/components/reports/SummaryFilter';
import { SummaryTable } from '@/components/reports/SummaryTable';
import { ExportButtons } from '@/components/reports/ExportButtons';
import { PayrollPeriodsManager } from '@/components/payroll/PayrollPeriodsManager';
import { ManualPunchesManager } from '@/components/payroll/ManualPunchesManager';
import { IncidentsManager } from '@/components/payroll/IncidentsManager';
import { EnterpriseVacationManager } from '@/components/vacations/EnterpriseVacationManager';
import { getSummaries, recalculateSummaries } from '@/api/reports';
import type { AttendanceSummary, SummaryStatus } from '@/types';
import { ShieldCheck, Sun } from 'lucide-react';

type ReportTab = 'periods' | 'summaries' | 'manual' | 'incidents' | 'vacations';

export const ReportsPage: React.FC = () => {
  const [activeTab, setActiveTab] = useState<ReportTab>('periods');

  // State for daily summaries tab
  const [summaries, setSummaries] = useState<AttendanceSummary[]>([]);
  const [startDate, setStartDate] = useState('2026-09-01');
  const [endDate, setEndDate] = useState(new Date().toISOString().substring(0, 10));
  const [pin, setPin] = useState('');
  const [status, setStatus] = useState<SummaryStatus | 'all'>('all');
  const [isRecalculating, setIsRecalculating] = useState(false);
  const [recalcNotification, setRecalcNotification] = useState<string | null>(null);

  const loadSummaries = async () => {
    const res = await getSummaries({
      fecha_inicio: startDate,
      fecha_fin: endDate,
      pin: pin.trim() || undefined,
      status: status,
    });
    setSummaries(res.items);
  };

  useEffect(() => {
    if (activeTab === 'summaries') {
      loadSummaries();
    }
  }, [startDate, endDate, pin, status, activeTab]);

  const handleRecalculate = async () => {
    setIsRecalculating(true);
    try {
      const res = await recalculateSummaries({
        fecha_inicio: startDate,
        fecha_fin: endDate,
        employee_pins: pin.trim() ? [pin.trim()] : undefined,
      });
      setRecalcNotification(res.message);
      await loadSummaries();
      setTimeout(() => setRecalcNotification(null), 5000);
    } finally {
      setIsRecalculating(false);
    }
  };

  // Aggregated KPIs for filtered records
  const totalRecords = summaries.length;
  const totalMinutos = summaries.reduce((acc, s) => acc + (Number(s.minutos_laborados) || 0), 0);
  const totalRetardosMin = summaries.reduce((acc, s) => acc + (Number(s.retardo_minutos) || 0), 0);
  const totalFaltas = summaries.filter(s => s.status === 'falta').length;

  return (
    <div className="space-y-6">
      {/* Top Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <div className="flex items-center space-x-2.5">
            <FileSpreadsheet className="h-5 w-5 text-primary" />
            <h1 className="text-2xl font-bold tracking-tight text-foreground">
              Módulo de Nómina, Cierres & Auditoría
            </h1>
          </div>
          <p className="text-xs text-muted-foreground mt-1">
            Periodos semanales/quincenales, layouts para CONTPAQi Nóminas & Aspel NOI, kardex diario y auditoría de checadas
          </p>
        </div>

        {activeTab === 'summaries' && (
          <ExportButtons data={summaries} filenamePrefix="reporte_asistencia" />
        )}
      </div>

      {/* Tabs Selector */}
      <div className="flex items-center space-x-2 border-b border-border/70 pb-2">
        <button
          onClick={() => setActiveTab('periods')}
          className={`flex items-center space-x-2 px-4 py-2 text-xs font-semibold rounded-lg transition-all ${
            activeTab === 'periods'
              ? 'bg-primary text-primary-foreground shadow-sm'
              : 'text-muted-foreground hover:bg-muted/60 hover:text-foreground'
          }`}
        >
          <Calendar className="h-4 w-4" />
          <span>Periodos & Layouts CONTPAQi / NOI</span>
        </button>

        <button
          onClick={() => setActiveTab('summaries')}
          className={`flex items-center space-x-2 px-4 py-2 text-xs font-semibold rounded-lg transition-all ${
            activeTab === 'summaries'
              ? 'bg-primary text-primary-foreground shadow-sm'
              : 'text-muted-foreground hover:bg-muted/60 hover:text-foreground'
          }`}
        >
          <SlidersHorizontal className="h-4 w-4" />
          <span>Kardex & Resumen Diario</span>
        </button>

        <button
          onClick={() => setActiveTab('manual')}
          className={`flex items-center space-x-2 px-4 py-2 text-xs font-semibold rounded-lg transition-all ${
            activeTab === 'manual'
              ? 'bg-primary text-primary-foreground shadow-sm'
              : 'text-muted-foreground hover:bg-muted/60 hover:text-foreground'
          }`}
        >
          <FileEdit className="h-4 w-4" />
          <span>Checadas Manuales & Auditoría</span>
        </button>

        <button
          onClick={() => setActiveTab('incidents')}
          className={`flex items-center space-x-2 px-4 py-2 text-xs font-semibold rounded-lg transition-all ${
            activeTab === 'incidents'
              ? 'bg-primary text-primary-foreground shadow-sm'
              : 'text-muted-foreground hover:bg-muted/60 hover:text-foreground'
          }`}
        >
          <ShieldCheck className="h-4 w-4" />
          <span>Incidencias Oficiales & IMSS</span>
        </button>

        <button
          onClick={() => setActiveTab('vacations')}
          className={`flex items-center space-x-2 px-4 py-2 text-xs font-semibold rounded-lg transition-all ${
            activeTab === 'vacations'
              ? 'bg-primary text-primary-foreground shadow-sm'
              : 'text-muted-foreground hover:bg-muted/60 hover:text-foreground'
          }`}
        >
          <Sun className="h-4 w-4 text-amber-400" />
          <span>Control de Vacaciones Enterprise</span>
        </button>
      </div>

      {/* Tab 1: Periodos de Nómina y Cierres */}
      {activeTab === 'periods' && <PayrollPeriodsManager />}

      {/* Tab 2: Resumen Diario de Asistencia */}
      {activeTab === 'summaries' && (
        <div className="space-y-6">
          {/* Recalculate Toast / Banner */}
          {recalcNotification && (
            <div className="rounded-xl border border-emerald-500/30 bg-emerald-500/10 p-3 text-xs text-emerald-400 flex items-center justify-between animate-slide-down">
              <span>{recalcNotification}</span>
              <button onClick={() => setRecalcNotification(null)} className="text-xs font-bold underline">
                Cerrar
              </button>
            </div>
          )}

          {/* Filters Toolbar */}
          <SummaryFilter
            startDate={startDate}
            endDate={endDate}
            pin={pin}
            status={status}
            onStartDateChange={setStartDate}
            onEndDateChange={setEndDate}
            onPinChange={setPin}
            onStatusChange={setStatus}
            onRecalculate={handleRecalculate}
            isRecalculating={isRecalculating}
          />

          {/* Metrics Strip */}
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
            <div className="rounded-xl border border-border/80 bg-card/60 p-3">
              <div className="text-[10px] text-muted-foreground uppercase font-semibold">Jornadas Evaluadas</div>
              <div className="text-xl font-bold font-mono text-foreground">{totalRecords}</div>
            </div>

            <div className="rounded-xl border border-border/80 bg-card/60 p-3">
              <div className="text-[10px] text-muted-foreground uppercase font-semibold">Horas Efectivas</div>
              <div className="text-xl font-bold font-mono text-primary">{hm(totalMinutos)} h</div>
            </div>

            <div className="rounded-xl border border-border/80 bg-card/60 p-3">
              <div className="text-[10px] text-muted-foreground uppercase font-semibold">Minutos de Retardo</div>
              <div className="text-xl font-bold font-mono text-amber-400">+{totalRetardosMin} min</div>
            </div>

            <div className="rounded-xl border border-border/80 bg-card/60 p-3">
              <div className="text-[10px] text-muted-foreground uppercase font-semibold">Faltas Detectadas</div>
              <div className="text-xl font-bold font-mono text-rose-400">{totalFaltas}</div>
            </div>
          </div>

          {/* Summaries Table */}
          <SummaryTable summaries={summaries} />
        </div>
      )}

      {/* Tab 3: Checadas Manuales y Auditoría */}
      {activeTab === 'manual' && <ManualPunchesManager />}

      {/* Tab 4: Incidencias Oficiales & IMSS */}
      {activeTab === 'incidents' && <IncidentsManager />}

      {/* Tab 5: Control de Vacaciones Enterprise */}
      {activeTab === 'vacations' && <EnterpriseVacationManager />}
    </div>
  );
};
