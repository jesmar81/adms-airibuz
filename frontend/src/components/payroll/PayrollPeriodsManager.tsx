import React, { useState, useEffect, useMemo, useCallback } from 'react';
import {
  Calendar,
  Lock,
  Unlock,
  Plus,
  Users,
  Trash2,
  RefreshCw,
  Search,
  ChevronRight,
  ChevronLeft,
  ChevronDown,
  History,
  ShieldCheck,
  Send,
  X,
} from 'lucide-react';
import { Button } from '@/components/ui/button';
import { PrenominaPanel } from '@/components/payroll/PrenominaPanel';
import { hm } from '@/lib/utils';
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
  getPayrollPeriodYears,
  getPayrollPeriodForDate,
  type PeriodYear,
  createWeeklyPeriod,
  getPayrollPeriodDetail,
  closePayrollPeriod,
  publishPayrollPeriod,
  extendClaimWindow,
  reopenPayrollPeriod,
  deletePayrollPeriod,
} from '@/api/payrollPeriods';
import type {
  PayrollPeriod,
  PayrollPeriodDetail,
} from '@/types';

// Helpers para cálculo de semanas ISO y predeterminados semanales
/** Fecha local YYYY-MM-DD desplazada `offsetWeeks` semanas desde hoy. */
function fmtMx(iso?: string | null): string {
  return iso ? new Date(iso).toLocaleString('es-MX', { timeZone: 'America/Mexico_City', weekday: 'short', day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' }) : '—';
}

function localDate(offsetWeeks = 0): string {
  const d = new Date();
  d.setDate(d.getDate() + offsetWeeks * 7);
  const pad = (n: number) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}

export const PayrollPeriodsManager: React.FC = () => {
  const [periods, setPeriods] = useState<PayrollPeriod[]>([]);
  const [selectedPeriodId, setSelectedPeriodId] = useState<string | null>(null);
  const [periodDetail, setPeriodDetail] = useState<PayrollPeriodDetail | null>(null);
  const [loadingList, setLoadingList] = useState(false);
  const [loadingDetail, setLoadingDetail] = useState(false);
  const [isClosing, setIsClosing] = useState(false);
  const [panelKey, setPanelKey] = useState(0);
  const notify = useCallback((text: string, type: 'success' | 'error') => setNotification({ text, type }), []);
  const [notification, setNotification] = useState<{ text: string; type: 'success' | 'error' } | null>(null);

  // Filtros de navegación compacta
  // Solo se carga un año a la vez (por omisión el actual): la lista no crece con el tiempo.
  const [filterYear, setFilterYear] = useState<string>(() => localDate().slice(0, 4));
  const [years, setYears] = useState<PeriodYear[]>([]);
  const [goToDate, setGoToDate] = useState('');
  const pendingSelectRef = React.useRef<string | null>(null);

  // Modal catálogo general de periodos
  const [isCatalogOpen, setIsCatalogOpen] = useState(false);
  const [catalogSearch, setCatalogSearch] = useState('');
  const [catalogStatusFilter, setCatalogStatusFilter] = useState<'all' | 'abierto' | 'cerrado'>('all');

  // Modal para nuevo periodo
  const [isCreateOpen, setIsCreateOpen] = useState(false);
  const [newFecha, setNewFecha] = useState(localDate());
  const [isCreating, setIsCreating] = useState(false);

  // Filtro de búsqueda en la tabla consolidada de empleados
  const [searchEmployee, setSearchEmployee] = useState('');

  const loadPeriods = async () => {
    setLoadingList(true);
    try {
      const [data, yrs] = await Promise.all([getPayrollPeriods(Number(filterYear)), getPayrollPeriodYears()]);
      setPeriods(data);
      setYears(yrs);
      const pending = pendingSelectRef.current;
      pendingSelectRef.current = null;
      if (pending && data.some(p => p.id === pending)) {
        setSelectedPeriodId(pending);
      } else if (data.length > 0 && !data.some(p => p.id === selectedPeriodId)) {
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
  }, [filterYear]);

  // Ir directo a la semana de cualquier fecha (de cualquier año) sin cargar todos los periodos.
  const handleGoToDate = async (fecha: string) => {
    setGoToDate(fecha);
    if (!/^\d{4}-\d{2}-\d{2}$/.test(fecha)) return;
    try {
      const p = await getPayrollPeriodForDate(fecha);
      if (!p) {
        setNotification({ text: `No hay periodo creado que incluya el ${fecha}.`, type: 'error' });
        return;
      }
      const yr = p.fecha_inicio.slice(0, 4);
      if (yr === filterYear) {
        setSelectedPeriodId(p.id);
      } else {
        pendingSelectRef.current = p.id;
        setFilterYear(yr);
      }
    } catch (err: any) {
      setNotification({ text: err.message || 'Error al buscar la semana', type: 'error' });
    }
  };

  useEffect(() => {
    if (selectedPeriodId) {
      loadPeriodDetail(selectedPeriodId);
    }
  }, [selectedPeriodId]);

  // Años disponibles computados a partir de los periodos
  const availableYears = useMemo(() => {
    const list = years.map(y => String(y.anio));
    if (!list.includes(filterYear)) list.push(filterYear);
    return list.sort().reverse();
  }, [years, filterYear]);

  // Periodos filtrados para la barra de navegación compacta
  const visiblePeriods = useMemo(() => {
    return periods;
  }, [periods]);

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
    setNewFecha(localDate());
    setIsCreateOpen(true);
  };

  const handleCreatePeriod = async (e: React.FormEvent) => {
    e.preventDefault();
    setIsCreating(true);
    try {
      const created = await createWeeklyPeriod(newFecha);
      setNotification({ text: `Periodo "${created.nombre}" creado exitosamente`, type: 'success' });
      setIsCreateOpen(false);
      const yr = created.fecha_inicio.slice(0, 4);
      pendingSelectRef.current = created.id;
      if (yr !== filterYear) {
        setFilterYear(yr);   // el efecto recarga ese año y abre el periodo creado
      } else {
        await loadPeriods();
      }
    } catch (err: any) {
      setNotification({ text: err.message || 'Error al crear periodo', type: 'error' });
    } finally {
      setIsCreating(false);
    }
  };

  const handlePublishPeriod = async (id: string) => {
    if (!window.confirm('¿Publicar la semana? Se recalcula, se congela una versión para revisión, se envía al portal de nómina para que cada trabajador vea sus tiempos y se generan los acuses para firma. Desde hoy corre el plazo de reclamaciones.')) return;
    setIsClosing(true);
    try {
      const p = await publishPayrollPeriod(id);
      setNotification({ text: `Semana publicada. Imprima los acuses. Cierre automático: ${fmtMx(p.cierre_programado)}.`, type: 'success' });
      await loadPeriods();
      await loadPeriodDetail(id);
    } catch (err: any) {
      const det = err?.data?.detail;
      const text = typeof det === 'object' && det?.mensaje ? `${det.mensaje} Revise el panel de pre-nómina.` : err.message || 'Error al publicar';
      setNotification({ text, type: 'error' });
    } finally {
      setIsClosing(false);
      setPanelKey(k => k + 1);
    }
  };

  const handleRepublish = async (id: string) => {
    if (!window.confirm('¿Publicar la versión corregida? Se recalcula la semana con las correcciones aprobadas y se envía a nómina reemplazando la versión anterior. El plazo de reclamaciones no cambia.')) return;
    setIsClosing(true);
    try {
      const p = await publishPayrollPeriod(id);
      setNotification({ text: `Versión corregida v${p.version} publicada.`, type: 'success' });
      await loadPeriods();
      await loadPeriodDetail(id);
    } catch (err: any) {
      const det = err?.data?.detail;
      setNotification({ text: typeof det === 'object' && det?.mensaje ? det.mensaje : err.message, type: 'error' });
    } finally {
      setIsClosing(false);
      setPanelKey(k => k + 1);
    }
  };

  const handleExtend = async (p: PayrollPeriod) => {
    const actual = p.reclamaciones_hasta ? new Date(new Date(p.reclamaciones_hasta).getTime() - 60000) : new Date();
    const sugerido = new Date(actual.getTime() + 86400000).toLocaleDateString('en-CA', { timeZone: 'America/Mexico_City' });
    const hasta = window.prompt('Último día para reclamar (AAAA-MM-DD). Solo un administrador puede extender el plazo:', sugerido);
    if (!hasta) return;
    const motivo = window.prompt('Motivo de la extensión (mín. 10 caracteres):');
    if (!motivo || motivo.trim().length < 10) {
      setNotification({ text: 'El motivo debe tener al menos 10 caracteres.', type: 'error' });
      return;
    }
    try {
      const r = await extendClaimWindow(p.id, hasta, motivo.trim());
      setNotification({ text: `Plazo extendido. Cierre automático: ${fmtMx(r.cierre_programado)}.`, type: 'success' });
      await loadPeriods();
    } catch (err: any) {
      setNotification({ text: typeof err?.data?.detail === 'string' ? err.data.detail : err.message, type: 'error' });
    }
  };

  const handleClosePeriod = async (id: string) => {
    if (!window.confirm('¿Cerrar la semana ahora? Se envía el cierre a nómina (y antes la versión final si hubo correcciones sin publicar). Normalmente el sistema la cierra solo.')) return;
    setIsClosing(true);
    try {
      await closePayrollPeriod(id);
      setNotification({ text: 'Semana cerrada: se envía el cierre a nómina, que ya puede tomarla.', type: 'success' });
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
              Consolidación semanal de tiempos e incidencias y envío a la nómina (Frappe) por webhook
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
                {availableYears.map(yr => {
                  const info = years.find(y => String(y.anio) === yr);
                  return (
                    <option key={yr} value={yr} className="bg-card text-foreground">
                      {yr}{info ? ` (${info.total}${info.sin_cerrar ? `, ${info.sin_cerrar} sin cerrar` : ''})` : ''}
                    </option>
                  );
                })}
              </select>
            </div>

            {/* Ir a la semana de una fecha, de cualquier año */}
            <label className="flex items-center gap-1.5 bg-background/80 border border-border/80 rounded-lg px-2.5 py-1 text-xs" title="Elige cualquier día y se abre la semana que lo contiene">
              <span className="text-[11px] text-muted-foreground font-medium">Ir a la semana del:</span>
              <input type="date" value={goToDate} onChange={e => handleGoToDate(e.target.value)}
                className="bg-transparent text-xs font-semibold text-foreground focus:outline-none" />
            </label>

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
                      {p.nombre} ({p.fecha_inicio} al {p.fecha_fin}) • {p.status === 'publicado' ? '📝 PUBLICADA' : p.status !== 'abierto' ? '🔒 CERRADO' : '🟢 ABIERTO'}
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
                  {selectedPeriod.status === 'publicado' ? (
                    <Badge variant="outline" className="text-xs flex items-center gap-1 bg-amber-500/15 text-amber-300 border-amber-500/30">
                      <Send className="h-3 w-3" />
                      Publicada para revisión y firma · v{selectedPeriod.version ?? 1}
                    </Badge>
                  ) : selectedPeriod.status !== 'abierto' ? (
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
                  {selectedPeriod.status === 'publicado' && (
                    <span className="text-amber-300">
                      • Reclamaciones hasta {fmtMx(selectedPeriod.reclamaciones_hasta && new Date(new Date(selectedPeriod.reclamaciones_hasta).getTime() - 60000).toISOString())}
                      {' '}• Cierre automático {fmtMx(selectedPeriod.cierre_programado)}
                    </span>
                  )}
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
                    onClick={() => handlePublishPeriod(selectedPeriod.id)}
                    disabled={isClosing}
                    className="h-8 text-xs bg-slate-800 hover:bg-slate-700 text-white font-medium flex items-center gap-1.5 border border-slate-700"
                  >
                    <Send className="h-3.5 w-3.5 text-amber-400" />
                    <span>{isClosing ? 'Recalculando y publicando…' : 'Publicar semana (revisión y firma)'}</span>
                  </Button>
                ) : selectedPeriod.status === 'publicado' ? (
                  <>
                    <Button
                      size="sm"
                      onClick={() => handleClosePeriod(selectedPeriod.id)}
                      disabled={isClosing || (!!selectedPeriod.reclamaciones_hasta && new Date(selectedPeriod.reclamaciones_hasta) > new Date())}
                      title="Se habilita al terminar el plazo de reclamaciones; el sistema la cierra solo."
                      className="h-8 text-xs bg-slate-800 hover:bg-slate-700 text-white font-medium flex items-center gap-1.5 border border-slate-700"
                    >
                      <Lock className="h-3.5 w-3.5 text-amber-400" />
                      <span>{isClosing ? 'Cerrando…' : 'Cerrar ahora y enviar a nómina'}</span>
                    </Button>
                    <Button
                      variant="outline"
                      size="sm"
                      onClick={() => handleRepublish(selectedPeriod.id)}
                      disabled={isClosing}
                      title="Envía la semana con las correcciones aprobadas; reemplaza a la versión publicada."
                      className="h-8 text-xs font-medium flex items-center gap-1.5"
                    >
                      <Send className="h-3.5 w-3.5" />
                      <span>Publicar versión corregida</span>
                    </Button>
                    <Button
                      variant="outline"
                      size="sm"
                      onClick={() => handleExtend(selectedPeriod)}
                      className="h-8 text-xs font-medium flex items-center gap-1.5"
                    >
                      <Calendar className="h-3.5 w-3.5" />
                      <span>Extender plazo</span>
                    </Button>
                    <Button
                      variant="outline"
                      size="sm"
                      onClick={() => handleReopenPeriod(selectedPeriod.id)}
                      className="h-8 text-xs font-medium flex items-center gap-1.5 border-amber-500/40 text-amber-400 hover:bg-amber-500/10"
                    >
                      <Unlock className="h-3.5 w-3.5" />
                      <span>Reabrir</span>
                    </Button>
                  </>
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

            {selectedPeriod.status === 'publicado' && selectedPeriod.cierre_bloqueo && (
              <div className="rounded-lg border border-rose-500/40 bg-rose-500/5 p-3 text-xs text-rose-300">
                <strong>El cierre automático está detenido:</strong> {selectedPeriod.cierre_bloqueo} Se reintenta cada 15 minutos.
              </div>
            )}

            <PrenominaPanel
              periodId={selectedPeriod.id} status={selectedPeriod.status}
              fechaInicio={selectedPeriod.fecha_inicio} fechaFin={selectedPeriod.fecha_fin}
              reclamacionesHasta={selectedPeriod.reclamaciones_hasta}
              refreshKey={`${panelKey}-${selectedPeriod.version}`} onNotify={notify}
              onChanged={() => loadPeriods()}
            />

          </div>

          {/* KPI Ribbon for Selected Period */}
          {periodDetail && periodDetail.totales && (
            <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-8 gap-2.5">
              {([
                ['Colaboradores', String(periodDetail.totales.total_colaboradores), 'text-foreground'],
                ['Laborado (h:mm)', hm(periodDetail.totales.minutos_laborados), 'text-primary'],
                ['No laborado', hm(periodDetail.totales.minutos_no_laborados), 'text-rose-400'],
                ['Extra dobles', hm(periodDetail.totales.minutos_extra_dobles), 'text-blue-400'],
                ['Extra triples', hm(periodDetail.totales.minutos_extra_triples), 'text-purple-400'],
                ['Faltas', String(periodDetail.totales.faltas), 'text-rose-400'],
                ['Retardos', String(periodDetail.totales.retardos), 'text-amber-400'],
                ['Pendientes', String(periodDetail.totales.jornadas_pendientes), periodDetail.totales.jornadas_pendientes ? 'text-amber-400' : 'text-muted-foreground'],
              ] as const).map(([label, value, color]) => (
                <div key={label} className="rounded-xl border border-border/80 bg-card/60 p-3">
                  <div className="text-[10px] text-muted-foreground uppercase font-semibold">{label}</div>
                  <div className={`text-lg font-bold font-mono ${color}`}>{value}</div>
                </div>
              ))}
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
                    <TableHead className="text-center">Laborado</TableHead>
                    <TableHead className="text-center">No laborado</TableHead>
                    <TableHead className="text-center">Extra dobles</TableHead>
                    <TableHead className="text-center">Extra triples</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {loadingDetail ? (
                    <TableRow>
                      <TableCell colSpan={14} className="h-32 text-center text-xs text-muted-foreground">
                        <div className="flex items-center justify-center space-x-2">
                          <RefreshCw className="h-4 w-4 animate-spin text-primary" />
                          <span>Calculando pre-nómina consolidada...</span>
                        </div>
                      </TableCell>
                    </TableRow>
                  ) : filteredEmployees.length === 0 ? (
                    <TableRow>
                      <TableCell colSpan={14} className="h-32 text-center text-xs text-muted-foreground">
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
                              title={`Injustificadas: ${emp.faltas} | Justificadas: ${emp.faltas_justificadas}`}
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
                              {emp.retardos} ({emp.minutos_retardo} min)
                            </span>
                          ) : (
                            <span className="text-muted-foreground">0</span>
                          )}
                        </TableCell>
                        <TableCell className="text-center font-bold text-foreground">
                          {hm(emp.minutos_laborados)}
                        </TableCell>
                        <TableCell className="text-center text-rose-400 font-medium">
                          {emp.minutos_no_laborados > 0 ? hm(emp.minutos_no_laborados) : '—'}
                        </TableCell>
                        <TableCell className="text-center text-blue-400 font-medium">
                          {emp.minutos_extra_dobles > 0 ? hm(emp.minutos_extra_dobles) : '—'}
                        </TableCell>
                        <TableCell className="text-center text-purple-400 font-medium">
                          {emp.minutos_extra_triples > 0 ? hm(emp.minutos_extra_triples) : '—'}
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
                Nueva semana de nómina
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

            <form onSubmit={handleCreatePeriod} className="space-y-3.5">
              <p className="text-xs text-muted-foreground">
                La nómina es semanal: elige cualquier día y se crea la semana completa que lo contiene, según el día de
                inicio de semana configurado en Cumplimiento.
              </p>
              <div className="flex flex-wrap gap-1.5">
                {([['Semana pasada', -1], ['Semana actual', 0], ['Siguiente semana', 1]] as const).map(([label, off]) => (
                  <button
                    key={label}
                    type="button"
                    onClick={() => setNewFecha(localDate(off))}
                    className="rounded-md border border-border/80 bg-background/80 px-2 py-1 text-[11px] font-medium text-foreground hover:bg-card hover:border-primary transition-colors"
                  >
                    {label}
                  </button>
                ))}
              </div>
              <div className="space-y-1">
                <label className="text-xs font-semibold text-foreground">Un día de la semana</label>
                <input
                  type="date"
                  required
                  value={newFecha}
                  onChange={e => setNewFecha(e.target.value)}
                  className="w-full rounded-lg border border-border/80 bg-background px-3 py-2 text-xs text-foreground font-mono focus:border-primary focus:outline-none focus:ring-1 focus:ring-primary"
                />
              </div>

              <div className="flex items-center justify-end space-x-2 pt-3 border-t border-border/70">
                <Button type="button" variant="outline" size="sm" onClick={() => setIsCreateOpen(false)} disabled={isCreating}>
                  Cancelar
                </Button>
                <Button type="submit" size="sm" disabled={isCreating} className="bg-primary hover:bg-primary/90 text-primary-foreground font-medium">
                  {isCreating ? 'Creando...' : 'Crear semana'}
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
