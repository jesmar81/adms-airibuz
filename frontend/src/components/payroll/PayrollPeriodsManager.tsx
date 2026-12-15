import React, { useState, useEffect, useMemo, useCallback } from 'react';
import {
  Calendar,
  Lock,
  Unlock,
  Download,
  Plus,
  FileSpreadsheet,
  FileText,
  Clock,
  Users,
  AlertCircle,
  CheckCircle2,
  Trash2,
  RefreshCw,
  Search,
  ExternalLink,
  ChevronRight,
  ChevronLeft,
  ChevronDown,
  History,
  Filter,
  ShieldCheck,
  ShieldAlert,
  Printer,
  Sparkles,
  X,
} from 'lucide-react';
import { Button } from '@/components/ui/button';
import { PrenominaPanel } from '@/components/payroll/PrenominaPanel';
import { Badge } from '@/components/ui/badge';
import {
  Table,
  TableHeader,
  TableBody,
  TableHead,
  TableRow,
  TableCell,
} from '@/components/ui/table';
import {
  getPayrollPeriods,
  createPayrollPeriod,
  getPayrollPeriodDetail,
  closePayrollPeriod,
  reopenPayrollPeriod,
  deletePayrollPeriod,
  downloadContpaqiLayout,
  downloadAspelNoiLayout,
  downloadPrenominaExcel,
  downloadEmployeeAttendancePdf,
  downloadPayrollPeriodBatchPdf,
} from '@/api/payrollPeriods';
import type {
  PayrollPeriod,
  PayrollPeriodType,
  PayrollPeriodDetail,
} from '@/types';

// Helpers para cálculo de semanas ISO y predeterminados semanales
function getISOWeekNumber(d: Date): number {
  const date = new Date(Date.UTC(d.getFullYear(), d.getMonth(), d.getDate()));
  const dayNum = date.getUTCDay() || 7;
  date.setUTCDate(date.getUTCDate() + 4 - dayNum);
  const yearStart = new Date(Date.UTC(date.getUTCFullYear(), 0, 1));
  return Math.ceil((((date.getTime() - yearStart.getTime()) / 86400000) + 1) / 7);
}

function getMondaySundayDates(offsetWeeks: number = 0): { start: string; end: string; name: string } {
  const now = new Date();
  const day = now.getDay();
  // Lunes de la semana seleccionada
  const diff = now.getDate() - day + (day === 0 ? -6 : 1) + (offsetWeeks * 7);
  const monday = new Date(now.getFullYear(), now.getMonth(), diff);
  const sunday = new Date(monday.getFullYear(), monday.getMonth(), monday.getDate() + 6);

  const weekNum = getISOWeekNumber(monday);
  const pad = (n: number) => String(n).padStart(2, '0');

  const startStr = `${monday.getFullYear()}-${pad(monday.getMonth() + 1)}-${pad(monday.getDate())}`;
  const endStr = `${sunday.getFullYear()}-${pad(sunday.getMonth() + 1)}-${pad(sunday.getDate())}`;
  const nameStr = `Semana ${weekNum} - ${monday.getFullYear()}`;
  return { start: startStr, end: endStr, name: nameStr };
}

function getQuincenaDates(isSecondHalf: boolean = new Date().getDate() > 15): { start: string; end: string; name: string } {
  const now = new Date();
  const pad = (n: number) => String(n).padStart(2, '0');
  const year = now.getFullYear();
  const month = now.getMonth();
  const monthName = now.toLocaleString('es-MX', { month: 'long' });

  if (isSecondHalf) {
    const lastDay = new Date(year, month + 1, 0).getDate();
    return {
      start: `${year}-${pad(month + 1)}-16`,
      end: `${year}-${pad(month + 1)}-${lastDay}`,
      name: `Quincena 2 ${monthName.charAt(0).toUpperCase() + monthName.slice(1)} ${year}`,
    };
  } else {
    return {
      start: `${year}-${pad(month + 1)}-01`,
      end: `${year}-${pad(month + 1)}-15`,
      name: `Quincena 1 ${monthName.charAt(0).toUpperCase() + monthName.slice(1)} ${year}`,
    };
  }
}

export const PayrollPeriodsManager: React.FC = () => {
  const [periods, setPeriods] = useState<PayrollPeriod[]>([]);
  const [selectedPeriodId, setSelectedPeriodId] = useState<string | null>(null);
  const [periodDetail, setPeriodDetail] = useState<PayrollPeriodDetail | null>(null);
  const [loadingList, setLoadingList] = useState(false);
  const [loadingDetail, setLoadingDetail] = useState(false);
  const [isExporting, setIsExporting] = useState<string | null>(null);
  const [isClosing, setIsClosing] = useState(false);
  const [panelKey, setPanelKey] = useState(0);
  const notify = useCallback((text: string, type: 'success' | 'error') => setNotification({ text, type }), []);
  const [notification, setNotification] = useState<{ text: string; type: 'success' | 'error' } | null>(null);

  // Filtros de navegación compacta
  const [filterYear, setFilterYear] = useState<string>('all');
  const [filterType, setFilterType] = useState<string>('all');

  // Modal catálogo general de periodos
  const [isCatalogOpen, setIsCatalogOpen] = useState(false);
  const [catalogSearch, setCatalogSearch] = useState('');
  const [catalogStatusFilter, setCatalogStatusFilter] = useState<'all' | 'abierto' | 'cerrado'>('all');

  // Modal para nuevo periodo
  const [isCreateOpen, setIsCreateOpen] = useState(false);
  const [newNombre, setNewNombre] = useState('');
  const [newTipo, setNewTipo] = useState<PayrollPeriodType>('semanal');
  const [newInicio, setNewInicio] = useState('');
  const [newFin, setNewFin] = useState('');
  const [newNotas, setNewNotas] = useState('');
  const [isCreating, setIsCreating] = useState(false);

  // Filtro de búsqueda en la tabla consolidada de empleados
  const [searchEmployee, setSearchEmployee] = useState('');

  const loadPeriods = async () => {
    setLoadingList(true);
    try {
      const data = await getPayrollPeriods();
      setPeriods(data);
      if (data.length > 0 && !selectedPeriodId) {
        setSelectedPeriodId(data[0].id);
      }
    } catch (err: any) {
      setNotification({ text: err.message || 'Error al cargar periodos', type: 'error' });
    } finally {
      setLoadingList(false);
    }
  };

  const loadPeriodDetail = async (id: string) => {
    setLoadingDetail(true);
    try {
      const detail = await getPayrollPeriodDetail(id);
      setPeriodDetail(detail);
    } catch (err: any) {
      setNotification({ text: err.message || 'Error al cargar pre-nómina', type: 'error' });
    } finally {
      setLoadingDetail(false);
    }
  };

  useEffect(() => {
    loadPeriods();
  }, []);

  useEffect(() => {
    if (selectedPeriodId) {
      loadPeriodDetail(selectedPeriodId);
    }
  }, [selectedPeriodId]);

  // Años disponibles computados a partir de los periodos
  const availableYears = useMemo(() => {
    const years = new Set<string>();
    periods.forEach(p => {
      if (p.fecha_inicio) {
        years.add(p.fecha_inicio.slice(0, 4));
      }
    });
    if (years.size === 0) years.add(String(new Date().getFullYear()));
    return Array.from(years).sort().reverse();
  }, [periods]);

  // Periodos filtrados para la barra de navegación compacta
  const visiblePeriods = useMemo(() => {
    return periods.filter(p => {
      if (filterYear !== 'all' && !p.fecha_inicio.startsWith(filterYear)) return false;
      if (filterType !== 'all' && p.tipo !== filterType) return false;
      return true;
    });
  }, [periods, filterYear, filterType]);

  // Asegurar que si el periodo seleccionado no está en los visibles, se seleccione el primero
  useEffect(() => {
    if (visiblePeriods.length > 0) {
      const exists = visiblePeriods.some(p => p.id === selectedPeriodId);
      if (!exists) {
        setSelectedPeriodId(visiblePeriods[0].id);
      }
    }
  }, [visiblePeriods, selectedPeriodId]);

  // Navegación por pasos (Semana anterior / siguiente)
  const currentPeriodIndex = visiblePeriods.findIndex(p => p.id === selectedPeriodId);
  const hasPrev = currentPeriodIndex > 0;
  const hasNext = currentPeriodIndex !== -1 && currentPeriodIndex < visiblePeriods.length - 1;

  const handlePrevPeriod = () => {
    if (hasPrev) {
      setSelectedPeriodId(visiblePeriods[currentPeriodIndex - 1].id);
    }
  };

  const handleNextPeriod = () => {
    if (hasNext) {
      setSelectedPeriodId(visiblePeriods[currentPeriodIndex + 1].id);
    }
  };

  // Atajos de teclado para navegación rápida de semanas
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.altKey && e.key === 'ArrowLeft') {
        e.preventDefault();
        handlePrevPeriod();
      } else if (e.altKey && e.key === 'ArrowRight') {
        e.preventDefault();
        handleNextPeriod();
      } else if (e.altKey && (e.key === 'n' || e.key === 'N')) {
        e.preventDefault();
        handleOpenCreateModal();
      } else if (e.altKey && (e.key === 'c' || e.key === 'C')) {
        e.preventDefault();
        setIsCatalogOpen(prev => !prev);
      }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [hasPrev, hasNext, currentPeriodIndex, visiblePeriods]);

  // Filtrado de periodos dentro del catálogo general
  const filteredCatalogPeriods = useMemo(() => {
    const q = catalogSearch.toLowerCase().trim();
    return periods.filter(p => {
      if (catalogStatusFilter === 'abierto' && p.status !== 'abierto') return false;
      if (catalogStatusFilter === 'cerrado' && p.status === 'abierto') return false;
      if (q) {
        const matchName = p.nombre.toLowerCase().includes(q);
        const matchDates = p.fecha_inicio.includes(q) || p.fecha_fin.includes(q);
        const matchType = p.tipo.toLowerCase().includes(q);
        const matchUser = p.cerrado_por && p.cerrado_por.toLowerCase().includes(q);
        if (!matchName && !matchDates && !matchType && !matchUser) return false;
      }
      return true;
    });
  }, [periods, catalogSearch, catalogStatusFilter]);

  const handleOpenCreateModal = () => {
    const def = getMondaySundayDates(0);
    setNewTipo('semanal');
    setNewInicio(def.start);
    setNewFin(def.end);
    setNewNombre(def.name);
    setNewNotas('');
    setIsCreateOpen(true);
  };

  const handleCreatePeriod = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newNombre.trim()) return;
    setIsCreating(true);
    try {
      const created = await createPayrollPeriod({
        nombre: newNombre.trim(),
        tipo: newTipo,
        fecha_inicio: newInicio,
        fecha_fin: newFin,
        notas: newNotas.trim() || undefined,
      });
      setNotification({ text: `Periodo "${created.nombre}" creado exitosamente`, type: 'success' });
      setIsCreateOpen(false);
      setNewNombre('');
      setNewNotas('');
      await loadPeriods();
      setSelectedPeriodId(created.id);
    } catch (err: any) {
      setNotification({ text: err.message || 'Error al crear periodo', type: 'error' });
    } finally {
      setIsCreating(false);
    }
  };

  const handleClosePeriod = async (id: string) => {
    if (!window.confirm('¿Cerrar la semana? Se recalcula, se congela una versión inmutable, se sella y se envía al sistema de nómina.')) return;
    setIsClosing(true);
    try {
      await closePayrollPeriod(id);
      setNotification({ text: 'Periodo cerrado: versión congelada, sellada y en envío a nómina.', type: 'success' });
      await loadPeriods();
      await loadPeriodDetail(id);
    } catch (err: any) {
      const det = err?.data?.detail;
      const text = typeof det === 'object' && det?.mensaje ? `${det.mensaje} Revise el panel de pre-nómina.` : err.message || 'Error al cerrar periodo';
      setNotification({ text, type: 'error' });
    } finally {
      setIsClosing(false);
      setPanelKey(k => k + 1);
    }
  };

  const handleReopenPeriod = async (id: string) => {
    const motivo = window.prompt(
      'Reabrir el periodo genera una NUEVA versión al volver a cerrar (la enviada se conserva). Escriba el motivo (mín. 10 caracteres):'
    );
    if (motivo === null) return;
    if (motivo.trim().length < 10) {
      setNotification({ text: 'El motivo de reapertura debe tener al menos 10 caracteres.', type: 'error' });
      return;
    }
    try {
      await reopenPayrollPeriod(id, motivo.trim());
      setNotification({ text: 'Periodo reabierto para edición.', type: 'success' });
      await loadPeriods();
      await loadPeriodDetail(id);
    } catch (err: any) {
      setNotification({ text: err.message || 'Error al reabrir periodo', type: 'error' });
    }
  };

  const handleDeletePeriod = async (id: string) => {
    if (!window.confirm('¿Está seguro de eliminar este periodo de nómina?')) return;
    try {
      await deletePayrollPeriod(id);
      setNotification({ text: 'Periodo eliminado.', type: 'success' });
      setPeriodDetail(null);
      setSelectedPeriodId(null);
      await loadPeriods();
    } catch (err: any) {
      setNotification({ text: err.message || 'Error al eliminar periodo', type: 'error' });
    }
  };

  const handleExport = async (type: 'contpaqi' | 'noi' | 'excel' | 'pdf_batch', periodId: string) => {
    setIsExporting(type);
    try {
      if (type === 'contpaqi') {
        await downloadContpaqiLayout(periodId);
        setNotification({ text: 'Layout CONTPAQi Nóminas descargado (.txt).', type: 'success' });
      } else if (type === 'noi') {
        await downloadAspelNoiLayout(periodId);
        setNotification({ text: 'Layout Aspel NOI descargado (.txt).', type: 'success' });
      } else if (type === 'excel') {
        await downloadPrenominaExcel(periodId);
        setNotification({ text: 'Pre-Nómina consolidada en Excel CSV descargada (.csv).', type: 'success' });
      } else if (type === 'pdf_batch') {
        await downloadPayrollPeriodBatchPdf(periodId);
        setNotification({ text: 'Expediente de firmas en lote en PDF descargado (.pdf).', type: 'success' });
      }
    } catch (err: any) {
      setNotification({ text: err.message || 'Error al descargar archivo', type: 'error' });
    } finally {
      setIsExporting(null);
    }
  };

  const handleExportEmployeePdf = async (periodId: string, pin: string) => {
    try {
      await downloadEmployeeAttendancePdf(periodId, pin);
      setNotification({ text: `Tarjeta checadora PDF descargada (PIN: ${pin}).`, type: 'success' });
    } catch (err: any) {
      setNotification({ text: err.message || 'Error al descargar tarjeta PDF', type: 'error' });
    }
  };

  const selectedPeriod = periods.find(p => p.id === selectedPeriodId);

  const filteredEmployees = (periodDetail?.employees || []).filter(e => {
    const q = searchEmployee.toLowerCase();
    return (
      e.employee_name.toLowerCase().includes(q) ||
      e.pin.includes(q) ||
      (e.numero_trabajador && e.numero_trabajador.toLowerCase().includes(q)) ||
      (e.rfc && e.rfc.toLowerCase().includes(q))
    );
  });

  return (
    <div className="space-y-4">
      {/* Toast Notification */}
      {notification && (
        <div
          className={`rounded-xl border p-3 text-xs flex items-center justify-between animate-slide-down ${
            notification.type === 'success'
              ? 'border-emerald-500/30 bg-emerald-500/10 text-emerald-400'
              : 'border-rose-500/30 bg-rose-500/10 text-rose-400'
          }`}
        >
          <span>{notification.text}</span>
          <button onClick={() => setNotification(null)} className="text-xs font-bold underline">
            Cerrar
          </button>
        </div>
      )}

      {/* Top Header & Compact Ribbon Navigator (100% Full-Width) */}
      <div className="rounded-2xl border border-border/80 bg-card/70 p-4 shadow-sm backdrop-blur-sm space-y-3">
        <div className="flex flex-col lg:flex-row lg:items-center lg:justify-between gap-3">
          <div>
            <div className="flex items-center space-x-2.5">
              <Calendar className="h-5 w-5 text-primary" />
              <h2 className="text-lg font-bold tracking-tight text-foreground">
                Periodos de Nómina & Cierre de Asistencia
              </h2>
            </div>
            <p className="text-xs text-muted-foreground mt-0.5">
              Consolidación de incidencias, cálculo de días pagaderos LFT y exportación a CONTPAQi / Aspel NOI
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {/* Botón Catálogo de Periodos */}
            <Button
              variant="outline"
              size="sm"
              onClick={() => setIsCatalogOpen(true)}
              className="h-8 text-xs font-medium border-border/80 hover:bg-card/90 flex items-center gap-1.5"
              title="Abrir catálogo completo con buscador y auditoría (Alt+C)"
            >
              <History className="h-3.5 w-3.5 text-muted-foreground" />
              <span>Catálogo ({periods.length})</span>
            </Button>

            {/* Botón Refrescar */}
            <Button
              variant="ghost"
              size="icon"
              onClick={loadPeriods}
              className="h-8 w-8 text-muted-foreground hover:text-foreground"
              title="Recargar periodos"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${loadingList ? 'animate-spin' : ''}`} />
            </Button>

            {/* Botón Nuevo Periodo (Corregido: Un solo icono + sin doble más) */}
            <Button
              size="sm"
              onClick={handleOpenCreateModal}
              className="h-8 text-xs font-medium bg-primary hover:bg-primary/90 text-primary-foreground flex items-center gap-1.5 shadow-md shadow-primary/20"
              title="Crear nuevo periodo (Alt+N)"
            >
              <Plus className="h-3.5 w-3.5" />
              <span>Nuevo Periodo</span>
            </Button>
          </div>
        </div>

        {/* Compact Period Switcher Bar with Year filter, Stepper, and Quick Select */}
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pt-3 border-t border-border/50">
          <div className="flex flex-wrap items-center gap-2">
            {/* Filtro por Año */}
            <div className="flex items-center gap-1.5 bg-background/80 border border-border/80 rounded-lg px-2.5 py-1 text-xs">
              <span className="text-[11px] text-muted-foreground font-medium">Año:</span>
              <select
                value={filterYear}
                onChange={e => setFilterYear(e.target.value)}
                className="bg-transparent text-xs font-bold text-foreground focus:outline-none cursor-pointer"
              >
                <option value="all" className="bg-card text-foreground">Todos</option>
                {availableYears.map(yr => (
                  <option key={yr} value={yr} className="bg-card text-foreground">{yr}</option>
                ))}
              </select>
            </div>

            {/* Filtro por Tipo */}
            <div className="flex items-center gap-1.5 bg-background/80 border border-border/80 rounded-lg px-2.5 py-1 text-xs">
              <span className="text-[11px] text-muted-foreground font-medium">Tipo:</span>
              <select
                value={filterType}
                onChange={e => setFilterType(e.target.value)}
                className="bg-transparent text-xs font-bold text-foreground focus:outline-none cursor-pointer"
              >
                <option value="all" className="bg-card text-foreground">Todos</option>
                <option value="semanal" className="bg-card text-foreground">Semanales (7d)</option>
                <option value="quincenal" className="bg-card text-foreground">Quincenales (15d)</option>
                <option value="catorcenal" className="bg-card text-foreground">Catorcenales (14d)</option>
                <option value="mensual" className="bg-card text-foreground">Mensuales</option>
              </select>
            </div>

            {/* Stepper Rápido: Anterior / Siguiente (Ideal para 52 semanas) */}
            <div className="flex items-center rounded-lg border border-border/80 bg-background/80 p-0.5">
              <Button
                variant="ghost"
                size="icon"
                onClick={handlePrevPeriod}
                disabled={!hasPrev}
                className="h-6 w-6 text-muted-foreground hover:text-foreground disabled:opacity-30"
                title="Semana / Periodo anterior (Alt+←)"
              >
                <ChevronLeft className="h-3.5 w-3.5" />
              </Button>
              <span className="px-2 text-[10px] text-muted-foreground font-mono font-medium">
                {visiblePeriods.length > 0 ? `${currentPeriodIndex + 1} de ${visiblePeriods.length}` : '0/0'}
              </span>
              <Button
                variant="ghost"
                size="icon"
                onClick={handleNextPeriod}
                disabled={!hasNext}
                className="h-6 w-6 text-muted-foreground hover:text-foreground disabled:opacity-30"
                title="Semana / Periodo siguiente (Alt+→)"
              >
                <ChevronRight className="h-3.5 w-3.5" />
              </Button>
            </div>
          </div>

          {/* Selector Desplegable Compacto del Periodo Activo */}
          {visiblePeriods.length > 0 ? (
            <div className="flex-1 max-w-md flex items-center gap-2">
              <div className="relative w-full">
                <select
                  value={selectedPeriodId || ''}
                  onChange={e => setSelectedPeriodId(e.target.value)}
                  aria-label="Seleccionar periodo activo"
                  className="w-full appearance-none rounded-lg border border-primary/40 bg-background/90 px-3 py-1.5 pr-8 text-xs font-semibold text-foreground shadow-sm focus:border-primary focus:outline-none focus:ring-1 focus:ring-primary cursor-pointer truncate"
                >
                  {visiblePeriods.map(p => (
                    <option key={p.id} value={p.id} className="bg-card text-foreground">
                      {p.nombre} ({p.fecha_inicio} al {p.fecha_fin}) • {p.status !== 'abierto' ? '🔒 CERRADO' : '🟢 ABIERTO'}
                    </option>
                  ))}
                </select>
                <ChevronDown className="pointer-events-none absolute right-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-muted-foreground" />
              </div>
            </div>
          ) : (
            <div className="text-xs text-muted-foreground italic">
              {periods.length === 0 ? 'No hay periodos creados aún.' : 'No hay periodos con los filtros seleccionados.'}
            </div>
          )}
        </div>
      </div>

      {/* Main Workspace (100% Screen Width) */}
      {!selectedPeriod ? (
        <div className="flex flex-col items-center justify-center rounded-2xl border border-dashed border-border/80 p-16 text-center bg-card/30">
          <Calendar className="h-10 w-10 text-muted-foreground mb-3" />
          <p className="text-base font-semibold text-foreground">No hay ningún periodo seleccionado</p>
          <p className="text-xs text-muted-foreground mt-1 max-w-md">
            Haga clic en <strong>"Nuevo Periodo"</strong> para generar la semana o quincena de cálculo de asistencias, o abra el <strong>"Catálogo"</strong> para elegir una semana previa.
          </p>
          <Button
            size="sm"
            onClick={handleOpenCreateModal}
            className="mt-4 h-8 text-xs bg-primary hover:bg-primary/90 text-primary-foreground flex items-center gap-1.5"
          >
            <Plus className="h-3.5 w-3.5" />
            <span>Crear Primer Periodo</span>
          </Button>
        </div>
      ) : (
        <div className="space-y-4">
          {/* Period Status Card & Export Toolbar */}
          <div className="rounded-2xl border border-border/80 bg-card/70 p-5 shadow-sm backdrop-blur-sm space-y-4">
            <div className="flex flex-col lg:flex-row lg:items-center lg:justify-between gap-4 border-b border-border/70 pb-4">
              <div>
                <div className="flex flex-wrap items-center gap-3">
                  <h3 className="text-xl font-bold text-foreground">{selectedPeriod.nombre}</h3>
                  <span className="text-[10px] font-mono uppercase px-2 py-0.5 rounded bg-muted/80 text-muted-foreground border border-border/60">
                    {selectedPeriod.tipo}
                  </span>
                  {selectedPeriod.status !== 'abierto' ? (
                    <Badge variant="outline" className={`text-xs flex items-center gap-1 ${selectedPeriod.status === 'enviado' ? 'bg-sky-500/15 text-sky-300 border-sky-500/30' : 'bg-slate-500/15 text-slate-300 border-slate-500/30'}`}>
                      <Lock className="h-3 w-3" />
                      {selectedPeriod.status === 'enviado' ? 'Enviado a nómina' : 'Cerrado'} · v{selectedPeriod.version ?? 1}
                    </Badge>
                  ) : (
                    <Badge variant="outline" className="text-xs bg-emerald-500/15 text-emerald-400 border-emerald-500/30 flex items-center gap-1">
                      <Unlock className="h-3 w-3" />
                      En Proceso / Abierto
                    </Badge>
                  )}
                </div>
                <p className="text-xs text-muted-foreground mt-1 flex flex-wrap items-center gap-2">
                  <span>
                    Rango oficial: <strong className="font-mono text-foreground">{selectedPeriod.fecha_inicio}</strong> al <strong className="font-mono text-foreground">{selectedPeriod.fecha_fin}</strong>
                  </span>
                  {selectedPeriod.status !== 'abierto' && selectedPeriod.cerrado_por && (
                    <span className="inline-flex items-center gap-1 text-[11px] text-emerald-400 font-mono">
                      <ShieldCheck className="h-3 w-3" />
                      Auditado por: {selectedPeriod.cerrado_por}
                    </span>
                  )}
                  {selectedPeriod.notas && <span className="italic">• {selectedPeriod.notas}</span>}
                  {selectedPeriod.motivo_reapertura && (
                    <span className="text-amber-400">• Reabierto por {selectedPeriod.reabierto_por}: “{selectedPeriod.motivo_reapertura}”</span>
                  )}
                </p>
              </div>

              {/* Actions: Close / Reopen / Delete */}
              <div className="flex flex-wrap items-center gap-2">
                {selectedPeriod.status === 'abierto' ? (
                  <Button
                    size="sm"
                    onClick={() => handleClosePeriod(selectedPeriod.id)}
                    disabled={isClosing}
                    className="h-8 text-xs bg-slate-800 hover:bg-slate-700 text-white font-medium flex items-center gap-1.5 border border-slate-700"
                  >
                    <Lock className="h-3.5 w-3.5 text-amber-400" />
                    <span>{isClosing ? 'Recalculando y cerrando…' : 'Cerrar semana y enviar a nómina'}</span>
                  </Button>
                ) : (
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={() => handleReopenPeriod(selectedPeriod.id)}
                    className="h-8 text-xs font-medium flex items-center gap-1.5 border-amber-500/40 text-amber-400 hover:bg-amber-500/10"
                  >
                    <Unlock className="h-3.5 w-3.5" />
                    <span>Reabrir para Ajustes</span>
                  </Button>
                )}

                {!selectedPeriod.version && (
                <Button
                  variant="ghost"
                  size="icon"
                  onClick={() => handleDeletePeriod(selectedPeriod.id)}
                  className="h-8 w-8 text-muted-foreground hover:text-rose-400"
                  title="Eliminar este periodo"
                >
                  <Trash2 className="h-4 w-4" />
                </Button>
                )}
              </div>
            </div>

            <PrenominaPanel periodId={selectedPeriod.id} status={selectedPeriod.status} refreshKey={`${panelKey}-${selectedPeriod.version}`} onNotify={notify} />

            {/* Direct Exporters Bar */}
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
              <div className="text-xs font-semibold text-muted-foreground">
                Exportación Oficial a Nóminas & Expediente de Firmas:
              </div>

              <div className="flex flex-wrap items-center gap-2">
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => handleExport('contpaqi', selectedPeriod.id)}
                  disabled={isExporting !== null}
                  className="h-8 text-xs flex items-center gap-1.5 border-blue-500/40 text-blue-400 hover:bg-blue-500/10 font-semibold"
                >
                  <FileText className="h-3.5 w-3.5" />
                  <span>{isExporting === 'contpaqi' ? 'Generando...' : 'CONTPAQi Nóminas (.txt)'}</span>
                </Button>

                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => handleExport('noi', selectedPeriod.id)}
                  disabled={isExporting !== null}
                  className="h-8 text-xs flex items-center gap-1.5 border-amber-500/40 text-amber-400 hover:bg-amber-500/10 font-semibold"
                >
                  <FileText className="h-3.5 w-3.5" />
                  <span>{isExporting === 'noi' ? 'Generando...' : 'Aspel NOI (.txt)'}</span>
                </Button>

                <Button
                  size="sm"
                  onClick={() => handleExport('excel', selectedPeriod.id)}
                  disabled={isExporting !== null}
                  className="h-8 text-xs flex items-center gap-1.5 bg-emerald-600 hover:bg-emerald-500 text-white font-semibold shadow-md shadow-emerald-600/20"
                >
                  <FileSpreadsheet className="h-3.5 w-3.5" />
                  <span>{isExporting === 'excel' ? 'Descargando...' : 'Pre-Nómina Excel (.csv)'}</span>
                </Button>

                <Button
                  size="sm"
                  onClick={() => handleExport('pdf_batch', selectedPeriod.id)}
                  disabled={isExporting !== null}
                  className="h-8 text-xs flex items-center gap-1.5 bg-indigo-600 hover:bg-indigo-500 text-white font-semibold shadow-md shadow-indigo-600/20"
                >
                  <Printer className="h-3.5 w-3.5" />
                  <span>{isExporting === 'pdf_batch' ? 'Generando PDF...' : 'Imprimir Lote Completo (PDF LFT)'}</span>
                </Button>
              </div>
            </div>
          </div>

          {/* KPI Ribbon for Selected Period */}
          {periodDetail && periodDetail.totales && (
            <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-8 gap-2.5">
              <div className="rounded-xl border border-border/80 bg-card/60 p-3">
                <div className="text-[10px] text-muted-foreground uppercase font-semibold">Colaboradores</div>
                <div className="text-lg font-bold font-mono text-foreground">
                  {periodDetail.totales.total_colaboradores}
                </div>
              </div>

              <div className="rounded-xl border border-border/80 bg-card/60 p-3">
                <div className="text-[10px] text-muted-foreground uppercase font-semibold">Horas Ordinarias</div>
                <div className="text-lg font-bold font-mono text-primary">
                  {periodDetail.totales.total_horas_trabajadas} hrs
                </div>
              </div>

              <div className="rounded-xl border border-border/80 bg-card/60 p-3">
                <div className="text-[10px] text-muted-foreground uppercase font-semibold">HE Dobles (HE2)</div>
                <div className="text-lg font-bold font-mono text-blue-400">
                  {periodDetail.totales.total_horas_extra_dobles} hrs
                </div>
              </div>

              <div className="rounded-xl border border-border/80 bg-card/60 p-3">
                <div className="text-[10px] text-muted-foreground uppercase font-semibold">HE Triples (HE3)</div>
                <div className="text-lg font-bold font-mono text-purple-400">
                  {periodDetail.totales.total_horas_extra_triples} hrs
                </div>
              </div>

              <div className="rounded-xl border border-border/80 bg-card/60 p-3">
                <div className="text-[10px] text-muted-foreground uppercase font-semibold">Incap. IMSS</div>
                <div className="text-lg font-bold font-mono text-amber-400">
                  {periodDetail.totales.total_incapacidades || 0}
                </div>
              </div>

              <div className="rounded-xl border border-border/80 bg-card/60 p-3">
                <div className="text-[10px] text-muted-foreground uppercase font-semibold">Vacaciones</div>
                <div className="text-lg font-bold font-mono text-sky-400">
                  {periodDetail.totales.total_vacaciones || 0}
                </div>
              </div>

              <div className="rounded-xl border border-border/80 bg-card/60 p-3">
                <div className="text-[10px] text-muted-foreground uppercase font-semibold">Total Faltas</div>
                <div className="text-lg font-bold font-mono text-rose-400">
                  {periodDetail.totales.total_faltas}
                </div>
              </div>

              <div className="rounded-xl border border-border/80 bg-card/60 p-3">
                <div className="text-[10px] text-muted-foreground uppercase font-semibold">Retardos</div>
                <div className="text-lg font-bold font-mono text-amber-400">
                  {periodDetail.totales.total_retardos}
                </div>
              </div>
            </div>
          )}

          {/* Pre-Nómina Consolidated Table (100% Full Width) */}
          <div className="rounded-2xl border border-border/80 bg-card overflow-hidden shadow-sm">
            <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between p-4 border-b border-border/70 gap-3">
              <div className="flex items-center space-x-2">
                <Users className="h-4 w-4 text-primary" />
                <span className="text-xs font-bold text-foreground">
                  Consolidado de Empleados ({filteredEmployees.length})
                </span>
              </div>

              <div className="relative w-full sm:w-64">
                <Search className="absolute left-2.5 top-2.5 h-3.5 w-3.5 text-muted-foreground" />
                <input
                  type="text"
                  placeholder="Buscar por PIN, nombre, RFC..."
                  value={searchEmployee}
                  onChange={e => setSearchEmployee(e.target.value)}
                  className="w-full rounded-lg border border-border/80 bg-background pl-8 pr-3 py-1.5 text-xs text-foreground placeholder:text-muted-foreground focus:border-primary focus:outline-none focus:ring-1 focus:ring-primary"
                />
              </div>
            </div>

            <div className="overflow-x-auto">
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>PIN</TableHead>
                    <TableHead>Colaborador</TableHead>
                    <TableHead>RFC / NSS</TableHead>
                    <TableHead className="text-center">Días Trab.</TableHead>
                    <TableHead className="text-center">Descanso</TableHead>
                    <TableHead className="text-center">Festivos</TableHead>
                    <TableHead className="text-center">Faltas</TableHead>
                    <TableHead className="text-center">Incap. IMSS</TableHead>
                    <TableHead className="text-center">Vacaciones</TableHead>
                    <TableHead className="text-center">Retardos</TableHead>
                    <TableHead className="text-center">Horas Efectivas</TableHead>
                    <TableHead className="text-center">HE2 (Dobles)</TableHead>
                    <TableHead className="text-center">HE3 (Triples)</TableHead>
                    <TableHead className="text-center font-bold text-primary">Días Pagaderos</TableHead>
                    <TableHead className="text-right">Tarjeta PDF</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {loadingDetail ? (
                    <TableRow>
                      <TableCell colSpan={15} className="h-32 text-center text-xs text-muted-foreground">
                        <div className="flex items-center justify-center space-x-2">
                          <RefreshCw className="h-4 w-4 animate-spin text-primary" />
                          <span>Calculando pre-nómina consolidada...</span>
                        </div>
                      </TableCell>
                    </TableRow>
                  ) : filteredEmployees.length === 0 ? (
                    <TableRow>
                      <TableCell colSpan={15} className="h-32 text-center text-xs text-muted-foreground">
                        No se encontraron empleados registrados en este periodo.
                      </TableCell>
                    </TableRow>
                  ) : (
                    filteredEmployees.map(emp => (
                      <TableRow key={emp.pin} className="hover:bg-muted/40 font-mono text-xs">
                        <TableCell className="font-semibold text-foreground">
                          {emp.pin}
                        </TableCell>
                        <TableCell className="font-sans font-medium text-foreground">
                          {emp.employee_name}
                          {emp.numero_trabajador && (
                            <span className="block text-[10px] text-muted-foreground font-mono">
                              No: {emp.numero_trabajador}
                            </span>
                          )}
                        </TableCell>
                        <TableCell className="text-muted-foreground text-[11px]">
                          <div>{emp.rfc || '—'}</div>
                          {emp.nss_imss && <div className="text-[10px] opacity-75">{emp.nss_imss}</div>}
                        </TableCell>
                        <TableCell className="text-center font-semibold text-foreground">
                          {emp.dias_trabajados}
                        </TableCell>
                        <TableCell className="text-center text-muted-foreground">
                          {emp.dias_descanso}
                        </TableCell>
                        <TableCell className="text-center text-muted-foreground">
                          {emp.dias_festivos + emp.dias_festivos_laborados}
                        </TableCell>
                        <TableCell className="text-center">
                          {emp.faltas > 0 ? (
                            <span
                              className="text-rose-400 font-bold px-1.5 py-0.5 rounded bg-rose-500/10 cursor-help"
                              title={`Injustificadas: ${emp.faltas_injustificadas ?? emp.faltas} | Justificadas: ${emp.faltas_justificadas ?? 0}`}
                            >
                              {emp.faltas}
                            </span>
                          ) : (
                            <span className="text-muted-foreground">0</span>
                          )}
                        </TableCell>
                        <TableCell className="text-center">
                          {(emp.incapacidades && emp.incapacidades > 0) ? (
                            <span className="text-amber-400 font-bold px-1.5 py-0.5 rounded bg-amber-500/10 border border-amber-500/25 cursor-help" title="Incapacidad expedida por IMSS">
                              {emp.incapacidades}d
                            </span>
                          ) : (
                            <span className="text-muted-foreground/40">—</span>
                          )}
                        </TableCell>
                        <TableCell className="text-center">
                          {(emp.vacaciones && emp.vacaciones > 0) ? (
                            <span className="text-sky-400 font-bold px-1.5 py-0.5 rounded bg-sky-500/10 border border-sky-500/25 cursor-help" title="Vacaciones de Ley">
                              {emp.vacaciones}d
                            </span>
                          ) : (
                            <span className="text-muted-foreground/40">—</span>
                          )}
                        </TableCell>
                        <TableCell className="text-center">
                          {emp.retardos > 0 ? (
                            <span className="text-amber-400 font-bold">
                              {emp.retardos} ({emp.retardo_minutos_total}m)
                            </span>
                          ) : (
                            <span className="text-muted-foreground">0</span>
                          )}
                        </TableCell>
                        <TableCell className="text-center font-bold text-foreground">
                          {emp.horas_trabajadas_total.toFixed(2)} hrs
                        </TableCell>
                        <TableCell className="text-center text-blue-400 font-medium">
                          {emp.horas_extra_dobles_total > 0 ? `${emp.horas_extra_dobles_total.toFixed(2)}h` : '—'}
                        </TableCell>
                        <TableCell className="text-center text-purple-400 font-medium">
                          {emp.horas_extra_triples_total > 0 ? `${emp.horas_extra_triples_total.toFixed(2)}h` : '—'}
                        </TableCell>
                        <TableCell className="text-center font-bold text-emerald-400 bg-emerald-500/5 text-sm">
                          {emp.dias_pagaderos.toFixed(1)}
                        </TableCell>
                        <TableCell className="text-right">
                          <Button
                            variant="ghost"
                            size="icon"
                            onClick={() => handleExportEmployeePdf(selectedPeriod.id, emp.pin)}
                            className="h-7 w-7 text-indigo-400 hover:text-indigo-300 hover:bg-indigo-500/10"
                            title={`Descargar Tarjeta Checadora Oficial LFT de ${emp.employee_name}`}
                          >
                            <Printer className="h-3.5 w-3.5" />
                          </Button>
                        </TableCell>
                      </TableRow>
                    ))
                  )}
                </TableBody>
              </Table>
            </div>
          </div>
        </div>
      )}

      {/* Modal Crear Periodo de Nómina con Atajos Rápidos */}
      {isCreateOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/70 backdrop-blur-sm animate-fade-in">
          <div className="relative w-full max-w-md rounded-2xl border border-border/90 bg-card p-6 shadow-2xl space-y-4">
            <div className="flex items-center justify-between border-b border-border/70 pb-3">
              <h3 className="text-base font-bold text-foreground flex items-center gap-2">
                <Calendar className="h-5 w-5 text-primary" />
                Nuevo Periodo de Nómina
              </h3>
              <Button
                variant="ghost"
                size="icon"
                onClick={() => setIsCreateOpen(false)}
                className="h-7 w-7 text-muted-foreground hover:text-foreground"
              >
                <X className="h-4 w-4" />
              </Button>
            </div>

            {/* Atajos Rápidos de 1 Clic para Semanas */}
            <div className="rounded-xl border border-primary/20 bg-primary/5 p-3 space-y-2">
              <div className="flex items-center gap-1.5 text-[11px] font-semibold text-primary">
                <Sparkles className="h-3.5 w-3.5" />
                <span>Autocompletar Fechas con 1 clic:</span>
              </div>
              <div className="flex flex-wrap gap-1.5">
                <button
                  type="button"
                  onClick={() => {
                    const def = getMondaySundayDates(0);
                    setNewTipo('semanal');
                    setNewInicio(def.start);
                    setNewFin(def.end);
                    setNewNombre(def.name);
                  }}
                  className="rounded-md border border-border/80 bg-background/80 px-2 py-1 text-[11px] font-medium text-foreground hover:bg-card hover:border-primary transition-colors"
                >
                  📅 Semana Actual
                </button>
                <button
                  type="button"
                  onClick={() => {
                    const def = getMondaySundayDates(1);
                    setNewTipo('semanal');
                    setNewInicio(def.start);
                    setNewFin(def.end);
                    setNewNombre(def.name);
                  }}
                  className="rounded-md border border-border/80 bg-background/80 px-2 py-1 text-[11px] font-medium text-foreground hover:bg-card hover:border-primary transition-colors"
                >
                  ⏭ Siguiente Semana
                </button>
                <button
                  type="button"
                  onClick={() => {
                    const def = getMondaySundayDates(-1);
                    setNewTipo('semanal');
                    setNewInicio(def.start);
                    setNewFin(def.end);
                    setNewNombre(def.name);
                  }}
                  className="rounded-md border border-border/80 bg-background/80 px-2 py-1 text-[11px] font-medium text-foreground hover:bg-card hover:border-primary transition-colors"
                >
                  ⏮ Semana Pasada
                </button>
                <button
                  type="button"
                  onClick={() => {
                    const def = getQuincenaDates();
                    setNewTipo('quincenal');
                    setNewInicio(def.start);
                    setNewFin(def.end);
                    setNewNombre(def.name);
                  }}
                  className="rounded-md border border-border/80 bg-background/80 px-2 py-1 text-[11px] font-medium text-foreground hover:bg-card hover:border-primary transition-colors"
                >
                  Quincena Actual
                </button>
              </div>
            </div>

            <form onSubmit={handleCreatePeriod} className="space-y-3.5">
              <div className="space-y-1">
                <label className="text-xs font-semibold text-foreground">Tipo de Periodo</label>
                <select
                  value={newTipo}
                  onChange={e => {
                    const val = e.target.value as PayrollPeriodType;
                    setNewTipo(val);
                    if (val === 'semanal') {
                      const def = getMondaySundayDates(0);
                      setNewInicio(def.start);
                      setNewFin(def.end);
                      setNewNombre(def.name);
                    } else if (val === 'quincenal') {
                      const def = getQuincenaDates();
                      setNewInicio(def.start);
                      setNewFin(def.end);
                      setNewNombre(def.name);
                    }
                  }}
                  className="w-full rounded-lg border border-border/80 bg-background px-3 py-2 text-xs text-foreground focus:border-primary focus:outline-none focus:ring-1 focus:ring-primary cursor-pointer"
                >
                  <option value="semanal">Semanal (7 días)</option>
                  <option value="quincenal">Quincenal (15 días)</option>
                  <option value="catorcenal">Catorcenal (14 días)</option>
                  <option value="mensual">Mensual</option>
                </select>
              </div>

              <div className="space-y-1">
                <label className="text-xs font-semibold text-foreground">Nombre del Periodo</label>
                <input
                  type="text"
                  required
                  placeholder="Ej. Semana 42 - 2026 o Quincena 1 Octubre"
                  value={newNombre}
                  onChange={e => setNewNombre(e.target.value)}
                  className="w-full rounded-lg border border-border/80 bg-background px-3 py-2 text-xs text-foreground focus:border-primary focus:outline-none focus:ring-1 focus:ring-primary"
                />
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div className="space-y-1">
                  <label className="text-xs font-semibold text-foreground">Fecha Inicio</label>
                  <input
                    type="date"
                    required
                    value={newInicio}
                    onChange={e => setNewInicio(e.target.value)}
                    className="w-full rounded-lg border border-border/80 bg-background px-3 py-2 text-xs text-foreground font-mono focus:border-primary focus:outline-none focus:ring-1 focus:ring-primary"
                  />
                </div>

                <div className="space-y-1">
                  <label className="text-xs font-semibold text-foreground">Fecha Fin</label>
                  <input
                    type="date"
                    required
                    value={newFin}
                    onChange={e => setNewFin(e.target.value)}
                    className="w-full rounded-lg border border-border/80 bg-background px-3 py-2 text-xs text-foreground font-mono focus:border-primary focus:outline-none focus:ring-1 focus:ring-primary"
                  />
                </div>
              </div>

              <div className="space-y-1">
                <label className="text-xs font-semibold text-foreground">Notas (Opcional)</label>
                <input
                  type="text"
                  placeholder="Observaciones de auditoría o de producción..."
                  value={newNotas}
                  onChange={e => setNewNotas(e.target.value)}
                  className="w-full rounded-lg border border-border/80 bg-background px-3 py-2 text-xs text-foreground focus:border-primary focus:outline-none focus:ring-1 focus:ring-primary"
                />
              </div>

              <div className="flex items-center justify-end space-x-2 pt-3 border-t border-border/70">
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  onClick={() => setIsCreateOpen(false)}
                  disabled={isCreating}
                >
                  Cancelar
                </Button>
                <Button
                  type="submit"
                  size="sm"
                  disabled={isCreating}
                  className="bg-primary hover:bg-primary/90 text-primary-foreground font-medium"
                >
                  {isCreating ? 'Creando...' : 'Crear Periodo'}
                </Button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Modal Catálogo General de Periodos de Nómina (Ideal para 52+ semanas) */}
      {isCatalogOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/70 backdrop-blur-sm animate-fade-in">
          <div className="relative w-full max-w-4xl max-h-[85vh] flex flex-col rounded-2xl border border-border/90 bg-card shadow-2xl overflow-hidden">
            {/* Header del Catálogo */}
            <div className="flex items-center justify-between border-b border-border/70 p-4 bg-muted/20">
              <div className="flex items-center space-x-2.5">
                <History className="h-5 w-5 text-primary" />
                <div>
                  <h3 className="text-base font-bold text-foreground">
                    Catálogo de Periodos de Nómina
                  </h3>
                  <p className="text-xs text-muted-foreground">
                    Historial completo de semanas y quincenas ({periods.length} registrados)
                  </p>
                </div>
              </div>

              <Button
                variant="ghost"
                size="icon"
                onClick={() => setIsCatalogOpen(false)}
                className="h-8 w-8 text-muted-foreground hover:text-foreground"
              >
                <X className="h-4 w-4" />
              </Button>
            </div>

            {/* Filtros del Catálogo */}
            <div className="p-4 border-b border-border/70 bg-card flex flex-col sm:flex-row gap-3 items-center justify-between">
              {/* Buscador */}
              <div className="relative w-full sm:w-72">
                <Search className="absolute left-2.5 top-1/2 -translate-y-1/2 h-3.5 w-3.5 text-muted-foreground" />
                <input
                  type="text"
                  placeholder="Buscar semana, fecha o responsable..."
                  value={catalogSearch}
                  onChange={e => setCatalogSearch(e.target.value)}
                  className="w-full rounded-lg border border-border/80 bg-background pl-8 pr-3 py-1.5 text-xs text-foreground focus:border-primary focus:outline-none focus:ring-1 focus:ring-primary"
                />
              </div>

              {/* Filtro de Estatus */}
              <div className="flex items-center gap-1.5 self-end sm:self-auto">
                <Button
                  variant={catalogStatusFilter === 'all' ? 'default' : 'outline'}
                  size="sm"
                  onClick={() => setCatalogStatusFilter('all')}
                  className="h-7 text-xs font-medium px-2.5"
                >
                  Todos ({periods.length})
                </Button>
                <Button
                  variant={catalogStatusFilter === 'abierto' ? 'default' : 'outline'}
                  size="sm"
                  onClick={() => setCatalogStatusFilter('abierto')}
                  className="h-7 text-xs font-medium px-2.5 text-emerald-400"
                >
                  Abiertos ({periods.filter(p => p.status === 'abierto').length})
                </Button>
                <Button
                  variant={catalogStatusFilter === 'cerrado' ? 'default' : 'outline'}
                  size="sm"
                  onClick={() => setCatalogStatusFilter('cerrado')}
                  className="h-7 text-xs font-medium px-2.5 text-slate-400"
                >
                  Cerrados ({periods.filter(p => p.status !== 'abierto').length})
                </Button>
              </div>
            </div>

            {/* Tabla de Periodos */}
            <div className="flex-1 overflow-y-auto p-4">
              {filteredCatalogPeriods.length === 0 ? (
                <div className="text-center py-12 text-xs text-muted-foreground">
                  No se encontraron periodos con los criterios de búsqueda.
                </div>
              ) : (
                <div className="rounded-xl border border-border/80 overflow-hidden">
                  <Table>
                    <TableHeader className="bg-muted/40">
                      <TableRow>
                        <TableHead className="text-xs">Periodo</TableHead>
                        <TableHead className="text-xs">Tipo</TableHead>
                        <TableHead className="text-xs">Fechas</TableHead>
                        <TableHead className="text-xs">Estatus</TableHead>
                        <TableHead className="text-xs">Auditoría</TableHead>
                        <TableHead className="text-xs text-right">Acciones</TableHead>
                      </TableRow>
                    </TableHeader>
                    <TableBody>
                      {filteredCatalogPeriods.map(p => {
                        const isSelected = p.id === selectedPeriodId;
                        const isClosed = p.status !== 'abierto';
                        return (
                          <TableRow
                            key={p.id}
                            className={`hover:bg-muted/20 transition-colors ${
                              isSelected ? 'bg-primary/5 font-semibold' : ''
                            }`}
                          >
                            <TableCell className="text-xs font-medium text-foreground">
                              <div className="flex items-center gap-1.5">
                                {isSelected && <span className="h-1.5 w-1.5 rounded-full bg-primary" />}
                                <span>{p.nombre}</span>
                              </div>
                            </TableCell>
                            <TableCell className="text-xs">
                              <span className="text-[10px] font-mono uppercase px-1.5 py-0.5 rounded bg-muted text-muted-foreground border border-border/60">
                                {p.tipo}
                              </span>
                            </TableCell>
                            <TableCell className="text-xs font-mono text-muted-foreground">
                              {p.fecha_inicio} al {p.fecha_fin}
                            </TableCell>
                            <TableCell className="text-xs">
                              {isClosed ? (
                                <Badge variant="outline" className="text-[10px] bg-slate-500/10 text-slate-400 border-slate-500/20 flex items-center gap-1 w-fit">
                                  <Lock className="h-2.5 w-2.5" />
                                  Cerrado
                                </Badge>
                              ) : (
                                <Badge variant="outline" className="text-[10px] bg-emerald-500/10 text-emerald-400 border-emerald-500/20 flex items-center gap-1 w-fit">
                                  <Unlock className="h-2.5 w-2.5" />
                                  Abierto
                                </Badge>
                              )}
                            </TableCell>
                            <TableCell className="text-[11px] text-muted-foreground font-mono">
                              {isClosed && p.cerrado_por ? `Por: ${p.cerrado_por}` : '—'}
                            </TableCell>
                            <TableCell className="text-right">
                              <div className="flex items-center justify-end gap-1.5">
                                <Button
                                  size="sm"
                                  variant={isSelected ? 'default' : 'outline'}
                                  onClick={() => {
                                    setSelectedPeriodId(p.id);
                                    setIsCatalogOpen(false);
                                  }}
                                  className="h-7 text-xs px-2.5"
                                >
                                  {isSelected ? 'Activo' : 'Cargar'}
                                </Button>
                                {isClosed ? (
                                  <Button
                                    variant="ghost"
                                    size="icon"
                                    onClick={() => handleReopenPeriod(p.id)}
                                    className="h-7 w-7 text-amber-400 hover:text-amber-300 hover:bg-amber-500/10"
                                    title="Reabrir periodo"
                                  >
                                    <Unlock className="h-3 w-3" />
                                  </Button>
                                ) : (
                                  <Button
                                    variant="ghost"
                                    size="icon"
                                    onClick={() => handleClosePeriod(p.id)}
                                    className="h-7 w-7 text-slate-400 hover:text-slate-300 hover:bg-slate-500/10"
                                    title="Cerrar periodo"
                                  >
                                    <Lock className="h-3 w-3" />
                                  </Button>
                                )}
                                <Button
                                  variant="ghost"
                                  size="icon"
                                  onClick={() => handleDeletePeriod(p.id)}
                                  className="h-7 w-7 text-muted-foreground hover:text-rose-400 hover:bg-rose-500/10"
                                  title="Eliminar periodo"
                                >
                                  <Trash2 className="h-3 w-3" />
                                </Button>
                              </div>
                            </TableCell>
                          </TableRow>
                        );
                      })}
                    </TableBody>
                  </Table>
                </div>
              )}
            </div>

            {/* Footer */}
            <div className="p-3 border-t border-border/70 bg-muted/10 flex items-center justify-between text-xs text-muted-foreground">
              <span>{filteredCatalogPeriods.length} de {periods.length} periodos mostrados</span>
              <Button
                variant="outline"
                size="sm"
                onClick={() => setIsCatalogOpen(false)}
                className="h-7 text-xs"
              >
                Cerrar
              </Button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
