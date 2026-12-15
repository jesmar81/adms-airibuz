import React, { useState, useEffect, useMemo } from 'react';
import {
  Sun,
  Calendar,
  CalendarDays,
  Clock,
  Search,
  Filter,
  Plus,
  RefreshCw,
  UserCheck,
  CheckCircle2,
  AlertCircle,
  AlertTriangle,
  FileText,
  DollarSign,
  TrendingUp,
  X,
  Plane,
  ShieldCheck,
  ArrowRight,
  Info,
  FileSpreadsheet,
} from 'lucide-react';
import { VacationImportModal } from './VacationImportModal';
import { Button } from '@/components/ui/button';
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
  getVacationsSummary,
  getEmployeesVacations,
  getEmployeeVacationKardex,
  simulateVacation,
  createVacationRequest,
} from '@/api/vacations';
import type {
  CompanyVacationsSummary,
  EmployeeVacationSummaryItem,
  EmployeeVacationLedgerResponse,
  IncidentDaysCalculationResponse,
} from '@/types';

export const EnterpriseVacationManager: React.FC = () => {
  const [summary, setSummary] = useState<CompanyVacationsSummary | null>(null);
  const [employees, setEmployees] = useState<EmployeeVacationSummaryItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [searchTerm, setSearchTerm] = useState('');
  const [filterBalance, setFilterBalance] = useState<'all' | 'with_balance' | 'zero_balance' | 'upcoming_anniversary'>('all');
  const [feedback, setFeedback] = useState<{ type: 'success' | 'error'; text: string } | null>(null);

  // Modal Solicitud de Vacaciones
  const [isRequestOpen, setIsRequestOpen] = useState(false);
  const [selectedUserId, setSelectedUserId] = useState<string>('');
  const [reqFechaInicio, setReqFechaInicio] = useState(new Date().toISOString().substring(0, 10));
  const [reqFechaFin, setReqFechaFin] = useState(new Date().toISOString().substring(0, 10));
  const [reqMotivo, setReqMotivo] = useState('Vacaciones Anuales');
  const [reqObservaciones, setReqObservaciones] = useState('');
  const [simResult, setSimResult] = useState<IncidentDaysCalculationResponse | null>(null);
  const [isSimulating, setIsSimulating] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);

  // Modal Kárdex de Vacaciones
  const [isKardexOpen, setIsKardexOpen] = useState(false);
  const [kardexData, setKardexData] = useState<EmployeeVacationLedgerResponse | null>(null);
  const [loadingKardex, setLoadingKardex] = useState(false);

  // Modal Tabla Oficial de Vacaciones México
  const [isTableModalOpen, setIsTableModalOpen] = useState(false);

  // Modal Importación Masiva de Vacaciones Restantes
  const [isImportModalOpen, setIsImportModalOpen] = useState(false);

  const loadData = async () => {
    setLoading(true);
    try {
      const [sumData, empsData] = await Promise.all([
        getVacationsSummary(),
        getEmployeesVacations(),
      ]);
      setSummary(sumData);
      setEmployees(empsData);
    } catch (err: any) {
      setFeedback({
        type: 'error',
        text: err?.message || 'Error al cargar módulo de vacaciones.',
      });
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, []);

  // Simulación en tiempo real de días al cambiar colaborador o fechas en el modal
  useEffect(() => {
    if (!isRequestOpen || !selectedUserId || !reqFechaInicio || !reqFechaFin) {
      setSimResult(null);
      return;
    }
    if (reqFechaFin < reqFechaInicio) {
      setSimResult(null);
      return;
    }

    let active = true;
    setIsSimulating(true);

    simulateVacation({
      biometric_user_id: selectedUserId,
      fecha_inicio: reqFechaInicio,
      fecha_fin: reqFechaFin,
      motivo: reqMotivo,
    })
      .then(res => {
        if (active) setSimResult(res);
      })
      .catch(() => {
        if (active) setSimResult(null);
      })
      .finally(() => {
        if (active) setIsSimulating(false);
      });

    return () => {
      active = false;
    };
  }, [isRequestOpen, selectedUserId, reqFechaInicio, reqFechaFin]);

  const handleOpenRequest = (user?: EmployeeVacationSummaryItem) => {
    if (user) {
      setSelectedUserId(user.biometric_user_id);
    } else if (employees.length > 0 && !selectedUserId) {
      setSelectedUserId(employees[0].biometric_user_id);
    }
    const today = new Date().toISOString().substring(0, 10);
    setReqFechaInicio(today);
    setReqFechaFin(today);
    setReqMotivo('Vacaciones Anuales');
    setReqObservaciones('');
    setIsRequestOpen(true);
  };

  const handleOpenKardex = async (userId: string) => {
    setIsKardexOpen(true);
    setLoadingKardex(true);
    try {
      const data = await getEmployeeVacationKardex(userId);
      setKardexData(data);
    } catch (err: any) {
      setFeedback({
        type: 'error',
        text: err?.message || 'Error al obtener kárdex de vacaciones.',
      });
      setIsKardexOpen(false);
    } finally {
      setLoadingKardex(false);
    }
  };

  const handleSendVacationRequest = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedUserId) {
      setFeedback({ type: 'error', text: 'Por favor selecciona un colaborador.' });
      return;
    }
    if (reqFechaFin < reqFechaInicio) {
      setFeedback({ type: 'error', text: 'La fecha fin no puede ser anterior a la fecha de inicio.' });
      return;
    }

    setIsSubmitting(true);
    try {
      const res = await createVacationRequest({
        biometric_user_id: selectedUserId,
        fecha_inicio: reqFechaInicio,
        fecha_fin: reqFechaFin,
        motivo: reqMotivo,
        observaciones: reqObservaciones.trim() || undefined,
      });

      setFeedback({
        type: 'success',
        text: res.message || 'Vacaciones registradas exitosamente.',
      });
      setIsRequestOpen(false);
      await loadData();
      setTimeout(() => setFeedback(null), 6000);
    } catch (err: any) {
      setFeedback({
        type: 'error',
        text: err?.message || 'Error al registrar la solicitud de vacaciones.',
      });
    } finally {
      setIsSubmitting(false);
    }
  };

  // Filtrado de colaboradores
  const filteredEmployees = useMemo(() => {
    return employees.filter(emp => {
      // Búsqueda
      const q = searchTerm.toLowerCase();
      const matchSearch =
        emp.employee_name.toLowerCase().includes(q) ||
        emp.employee_pin.toLowerCase().includes(q) ||
        (emp.numero_trabajador && emp.numero_trabajador.toLowerCase().includes(q));

      if (!matchSearch) return false;

      // Filtro de saldo
      if (filterBalance === 'with_balance') return emp.saldo_disponible > 0;
      if (filterBalance === 'zero_balance') return emp.saldo_disponible === 0;
      if (filterBalance === 'upcoming_anniversary') {
        return typeof emp.dias_hasta_aniversario === 'number' && emp.dias_hasta_aniversario >= 0 && emp.dias_hasta_aniversario <= 30;
      }
      return true;
    });
  }, [employees, searchTerm, filterBalance]);

  return (
    <div className="space-y-6 animate-fade-in">
      {/* Feedback Banner */}
      {feedback && (
        <div
          className={`p-3.5 rounded-xl border flex items-center justify-between text-xs font-semibold ${
            feedback.type === 'success'
              ? 'border-emerald-500/40 bg-emerald-500/10 text-emerald-400'
              : 'border-rose-500/40 bg-rose-500/10 text-rose-400'
          }`}
        >
          <div className="flex items-center gap-2">
            {feedback.type === 'success' ? (
              <CheckCircle2 className="h-4 w-4 shrink-0" />
            ) : (
              <AlertCircle className="h-4 w-4 shrink-0" />
            )}
            <span>{feedback.text}</span>
          </div>
          <button onClick={() => setFeedback(null)} className="underline text-xs">
            Cerrar
          </button>
        </div>
      )}

      {/* Header & Acciones */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <div className="flex items-center space-x-2.5">
            <Sun className="h-6 w-6 text-amber-400" />
            <h1 className="text-2xl font-bold tracking-tight text-foreground">
              Control de Vacaciones Enterprise & Antigüedad
            </h1>
          </div>
          <p className="text-xs text-muted-foreground mt-1">
            Gestión inteligente de saldos de vacaciones, kárdex por periodos de aniversario, prima vacacional y exclusión automática de días de descanso semanal
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Button
            variant="outline"
            size="sm"
            onClick={() => setIsTableModalOpen(true)}
            className="h-8 text-xs flex items-center gap-1.5 border-border/80"
          >
            <Info className="h-3.5 w-3.5 text-primary" />
            Tabla de Vacaciones México
          </Button>

          <Button
            variant="outline"
            size="sm"
            onClick={() => setIsImportModalOpen(true)}
            className="h-8 text-xs flex items-center gap-1.5 border-amber-500/30 text-amber-400 hover:bg-amber-500/10"
            title="Importar saldo disponible de vacaciones restantes de tus trabajadores"
          >
            <FileSpreadsheet className="h-3.5 w-3.5 text-amber-500" />
            Importar Vacaciones Restantes
          </Button>

          <Button
            variant="outline"
            size="sm"
            onClick={loadData}
            disabled={loading}
            className="h-8 text-xs flex items-center gap-1.5"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
            Actualizar
          </Button>

          <Button
            size="sm"
            onClick={() => handleOpenRequest()}
            className="h-8 text-xs flex items-center gap-1.5 bg-primary text-primary-foreground shadow-sm"
          >
            <Plus className="h-3.5 w-3.5" />
            Nueva Solicitud de Vacaciones
          </Button>
        </div>
      </div>

      {/* KPI Metric Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="p-4 rounded-xl border border-border/70 bg-card/60 backdrop-blur shadow-sm space-y-1.5">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold text-muted-foreground uppercase tracking-wider">
              Saldo Total Disponible
            </span>
            <Sun className="h-4 w-4 text-amber-400" />
          </div>
          <div className="text-2xl font-bold text-foreground">
            {summary?.total_dias_disponibles_plantilla ?? 0}{' '}
            <span className="text-xs font-normal text-muted-foreground">días hábiles</span>
          </div>
          <p className="text-[11px] text-muted-foreground">
            Acumulado en plantilla ({summary?.total_colaboradores_activos ?? 0} colaboradores activos)
          </p>
        </div>

        <div className="p-4 rounded-xl border border-border/70 bg-card/60 backdrop-blur shadow-sm space-y-1.5">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold text-muted-foreground uppercase tracking-wider">
              De Vacaciones Hoy
            </span>
            <Plane className="h-4 w-4 text-sky-400" />
          </div>
          <div className="text-2xl font-bold text-sky-400 flex items-center gap-2">
            {summary?.colaboradores_vacaciones_hoy ?? 0}
            {(summary?.colaboradores_vacaciones_hoy ?? 0) > 0 && (
              <span className="h-2 w-2 rounded-full bg-emerald-400 animate-pulse" />
            )}
          </div>
          <p className="text-[11px] text-muted-foreground">
            Colaboradores ausentes por vacaciones autorizadas
          </p>
        </div>

        <div className="p-4 rounded-xl border border-border/70 bg-card/60 backdrop-blur shadow-sm space-y-1.5">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold text-muted-foreground uppercase tracking-wider">
              Días Tomados este Año
            </span>
            <TrendingUp className="h-4 w-4 text-emerald-400" />
          </div>
          <div className="text-2xl font-bold text-foreground">
            {summary?.total_dias_disfrutados_anio ?? 0}{' '}
            <span className="text-xs font-normal text-muted-foreground">días</span>
          </div>
          <p className="text-[11px] text-muted-foreground">
            Disfrutados en el año calendario en curso
          </p>
        </div>

        <div className="p-4 rounded-xl border border-border/70 bg-card/60 backdrop-blur shadow-sm space-y-1.5">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold text-muted-foreground uppercase tracking-wider">
              Próximos Aniversarios
            </span>
            <CalendarDays className="h-4 w-4 text-indigo-400" />
          </div>
          <div className="text-2xl font-bold text-indigo-400">
            {summary?.colaboradores_proximo_aniversario ?? 0}
          </div>
          <p className="text-[11px] text-muted-foreground">
            Colaboradores que generan nuevo derecho en ≤ 30 días
          </p>
        </div>
      </div>

      {/* Barra de Filtros y Búsqueda */}
      <div className="flex flex-col sm:flex-row items-stretch sm:items-center justify-between gap-3 p-3 rounded-xl border border-border/70 bg-card/40">
        <div className="relative flex-1 max-w-md">
          <Search className="absolute left-3 top-2.5 h-4 w-4 text-muted-foreground" />
          <input
            type="text"
            placeholder="Buscar por colaborador, PIN o número de empleado..."
            value={searchTerm}
            onChange={e => setSearchTerm(e.target.value)}
            className="w-full pl-9 pr-3 py-1.5 rounded-lg border border-border/80 bg-background text-xs text-foreground placeholder:text-muted-foreground focus:outline-none focus:border-primary"
          />
        </div>

        <div className="flex items-center space-x-1 overflow-x-auto text-xs">
          <button
            onClick={() => setFilterBalance('all')}
            className={`px-3 py-1.5 rounded-lg font-medium transition-all ${
              filterBalance === 'all'
                ? 'bg-primary text-primary-foreground shadow-sm'
                : 'text-muted-foreground hover:bg-muted/60'
            }`}
          >
            Todos ({employees.length})
          </button>
          <button
            onClick={() => setFilterBalance('with_balance')}
            className={`px-3 py-1.5 rounded-lg font-medium transition-all ${
              filterBalance === 'with_balance'
                ? 'bg-primary text-primary-foreground shadow-sm'
                : 'text-muted-foreground hover:bg-muted/60'
            }`}
          >
            Con Saldo
          </button>
          <button
            onClick={() => setFilterBalance('zero_balance')}
            className={`px-3 py-1.5 rounded-lg font-medium transition-all ${
              filterBalance === 'zero_balance'
                ? 'bg-primary text-primary-foreground shadow-sm'
                : 'text-muted-foreground hover:bg-muted/60'
            }`}
          >
            Sin Saldo
          </button>
          <button
            onClick={() => setFilterBalance('upcoming_anniversary')}
            className={`px-3 py-1.5 rounded-lg font-medium transition-all ${
              filterBalance === 'upcoming_anniversary'
                ? 'bg-primary text-primary-foreground shadow-sm'
                : 'text-muted-foreground hover:bg-muted/60'
            }`}
          >
            Aniversario Cercano
          </button>
        </div>
      </div>

      {/* Tabla Principal de Saldos de Vacaciones */}
      <div className="rounded-xl border border-border/80 bg-card overflow-hidden shadow-sm">
        <Table>
          <TableHeader>
            <TableRow className="border-b border-border/80 bg-muted/30">
              <TableHead className="font-bold text-xs">Colaborador</TableHead>
              <TableHead className="font-bold text-xs">Horario & Descansos</TableHead>
              <TableHead className="font-bold text-xs">Fecha Alta & Antigüedad</TableHead>
              <TableHead className="text-center font-bold text-xs">Días Ganados</TableHead>
              <TableHead className="text-center font-bold text-xs">Gozados</TableHead>
              <TableHead className="text-center font-bold text-xs">Saldo Disponible</TableHead>
              <TableHead className="font-bold text-xs">Próximo Aniversario</TableHead>
              <TableHead className="text-right font-bold text-xs">Acciones</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {loading ? (
              <TableRow>
                <TableCell colSpan={8} className="text-center py-12 text-xs text-muted-foreground">
                  <RefreshCw className="h-5 w-5 animate-spin mx-auto mb-2 text-primary" />
                  Cargando saldos de vacaciones...
                </TableCell>
              </TableRow>
            ) : filteredEmployees.length === 0 ? (
              <TableRow>
                <TableCell colSpan={8} className="text-center py-12 text-xs text-muted-foreground">
                  No se encontraron colaboradores con los criterios seleccionados.
                </TableCell>
              </TableRow>
            ) : (
              filteredEmployees.map(emp => {
                const pctUsado =
                  emp.dias_totales_derecho > 0
                    ? Math.round((emp.dias_disfrutados / emp.dias_totales_derecho) * 100)
                    : 0;

                return (
                  <TableRow key={emp.biometric_user_id} className="hover:bg-muted/20 border-b border-border/50 text-xs">
                    {/* Colaborador */}
                    <TableCell>
                      <div className="space-y-0.5">
                        <div className="font-bold text-foreground flex items-center gap-2">
                          <span className="font-mono text-primary font-semibold">PIN {emp.employee_pin}</span>
                          <span>{emp.employee_name}</span>
                        </div>
                        {emp.numero_trabajador && (
                          <div className="text-[11px] text-muted-foreground">
                            Empl. #{emp.numero_trabajador}
                          </div>
                        )}
                      </div>
                    </TableCell>

                    {/* Horario y Descansos */}
                    <TableCell>
                      <div className="space-y-0.5">
                        <span className="font-medium text-foreground block">
                          {emp.turno_nombre || 'Turno Estándar'}
                        </span>
                        <span className="text-[11px] text-muted-foreground">
                          {emp.dias_laborales_semana?.length === 5
                            ? 'Descanso Sáb y Dom'
                            : emp.dias_laborales_semana?.length === 6
                            ? 'Descanso Dom'
                            : `${emp.dias_laborales_semana?.length || 5} días/sem`}
                        </span>
                      </div>
                    </TableCell>

                    {/* Fecha Alta & Antigüedad */}
                    <TableCell>
                      <div className="space-y-0.5">
                        <div className="font-semibold text-foreground">
                          {emp.antiguedad_texto}
                        </div>
                        <div className="text-[11px] text-muted-foreground">
                          Alta: {emp.fecha_alta || 'Sin fecha registrada'}
                        </div>
                      </div>
                    </TableCell>

                    {/* Días Ganados */}
                    <TableCell className="text-center font-bold text-foreground">
                      {emp.dias_totales_derecho} d
                    </TableCell>

                    {/* Días Gozados */}
                    <TableCell className="text-center">
                      <span className="font-semibold text-muted-foreground">
                        {emp.dias_disfrutados} d
                      </span>
                    </TableCell>

                    {/* Saldo Disponible */}
                    <TableCell className="text-center">
                      <div className="inline-flex flex-col items-center gap-1">
                        <Badge
                          className={`font-mono font-bold px-2 py-0.5 text-xs ${
                            emp.saldo_disponible >= 6
                              ? 'bg-emerald-500/15 text-emerald-400 border border-emerald-500/30'
                              : emp.saldo_disponible > 0
                              ? 'bg-amber-500/15 text-amber-400 border border-amber-500/30'
                              : 'bg-muted text-muted-foreground border border-border'
                          }`}
                        >
                          {emp.saldo_disponible} {emp.saldo_disponible === 1 ? 'día' : 'días'}
                        </Badge>
                        <div className="w-16 bg-muted/60 rounded-full h-1 overflow-hidden">
                          <div
                            className="bg-primary h-full rounded-full transition-all"
                            style={{ width: `${Math.min(100, pctUsado)}%` }}
                          />
                        </div>
                      </div>
                    </TableCell>

                    {/* Próximo Aniversario */}
                    <TableCell>
                      {emp.proximo_aniversario ? (
                        <div className="space-y-0.5">
                          <span className="text-foreground font-medium block">
                            {emp.proximo_aniversario}
                          </span>
                          {typeof emp.dias_hasta_aniversario === 'number' && emp.dias_hasta_aniversario <= 30 && (
                            <span className="text-[10px] text-amber-400 font-bold bg-amber-500/10 px-1.5 py-0.2 rounded border border-amber-500/20">
                              en {emp.dias_hasta_aniversario}d
                            </span>
                          )}
                        </div>
                      ) : (
                        <span className="text-muted-foreground">-</span>
                      )}
                    </TableCell>

                    {/* Acciones */}
                    <TableCell className="text-right">
                      <div className="flex items-center justify-end gap-1.5">
                        <Button
                          variant="outline"
                          size="sm"
                          onClick={() => handleOpenKardex(emp.biometric_user_id)}
                          className="h-7 px-2 text-[11px] flex items-center gap-1"
                        >
                          <FileText className="h-3 w-3" />
                          Kárdex
                        </Button>

                        <Button
                          size="sm"
                          onClick={() => handleOpenRequest(emp)}
                          className="h-7 px-2 text-[11px] flex items-center gap-1 bg-primary text-primary-foreground"
                        >
                          <Plus className="h-3 w-3" />
                          Solicitar
                        </Button>
                      </div>
                    </TableCell>
                  </TableRow>
                );
              })
            )}
          </TableBody>
        </Table>
      </div>

      {/* Modal: Solicitar Vacaciones Inteligente */}
      {isRequestOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/70 backdrop-blur-sm animate-fade-in">
          <div className="relative w-full max-w-xl rounded-2xl border border-border/90 bg-card p-6 shadow-2xl space-y-4 max-h-[90vh] overflow-y-auto">
            <div className="flex items-center justify-between pb-3 border-b border-border/70">
              <div className="flex items-center gap-2">
                <Sun className="h-5 w-5 text-amber-400" />
                <h3 className="text-base font-bold text-foreground">
                  Solicitud Inteligente de Vacaciones
                </h3>
              </div>
              <button
                onClick={() => setIsRequestOpen(false)}
                className="text-muted-foreground hover:text-foreground text-sm font-bold"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            <form onSubmit={handleSendVacationRequest} className="space-y-4 text-xs">
              {/* Colaborador */}
              <div className="space-y-1.5">
                <label className="font-semibold text-foreground">
                  Colaborador <span className="text-rose-500">*</span>
                </label>
                <select
                  value={selectedUserId}
                  onChange={e => setSelectedUserId(e.target.value)}
                  required
                  className="w-full rounded-lg border border-border/80 bg-background px-3 py-2 text-xs text-foreground focus:border-primary focus:outline-none"
                >
                  <option value="">-- Seleccionar Colaborador --</option>
                  {employees.map(u => (
                    <option key={u.biometric_user_id} value={u.biometric_user_id}>
                      PIN {u.employee_pin} - {u.employee_name} (Saldo: {u.saldo_disponible} d)
                    </option>
                  ))}
                </select>
              </div>

              {/* Rango de Fechas */}
              <div className="grid grid-cols-2 gap-3">
                <div className="space-y-1.5">
                  <label className="font-semibold text-foreground">Fecha Inicio</label>
                  <input
                    type="date"
                    value={reqFechaInicio}
                    onChange={e => setReqFechaInicio(e.target.value)}
                    required
                    className="w-full rounded-lg border border-border/80 bg-background px-3 py-2 text-xs text-foreground focus:border-primary focus:outline-none"
                  />
                </div>

                <div className="space-y-1.5">
                  <label className="font-semibold text-foreground">Fecha Fin</label>
                  <input
                    type="date"
                    value={reqFechaFin}
                    onChange={e => setReqFechaFin(e.target.value)}
                    required
                    className="w-full rounded-lg border border-border/80 bg-background px-3 py-2 text-xs text-foreground focus:border-primary focus:outline-none"
                  />
                </div>
              </div>

              {/* Banner de Desglose Inteligente según Horario */}
              {isSimulating ? (
                <div className="p-3 rounded-lg border border-border bg-muted/20 text-center text-muted-foreground flex items-center justify-center gap-2">
                  <RefreshCw className="h-4 w-4 animate-spin text-primary" />
                  <span>Consultando horario del trabajador y festivos...</span>
                </div>
              ) : simResult ? (
                <div className="p-3.5 rounded-xl border border-primary/30 bg-primary/5 space-y-3">
                  <div className="flex items-center justify-between text-xs font-bold text-foreground">
                    <span className="flex items-center gap-1.5">
                      <ShieldCheck className="h-4 w-4 text-primary" />
                      Cómputo Normativo según Horario: {simResult.turno_nombre}
                    </span>
                    <Badge variant="outline" className="font-mono text-primary border-primary/30">
                      {simResult.dias_efectivos} {simResult.dias_efectivos === 1 ? 'Día Hábil' : 'Días Hábiles'}
                    </Badge>
                  </div>

                  <div className="grid grid-cols-3 gap-2 text-center text-[11px]">
                    <div className="p-2 rounded-lg bg-card/60 border border-border/70">
                      <span className="text-muted-foreground block">Días Naturales</span>
                      <span className="font-bold text-foreground text-sm">{simResult.dias_totales} d</span>
                    </div>

                    <div className="p-2 rounded-lg bg-card/60 border border-border/70">
                      <span className="text-muted-foreground block">Descansos Exentos</span>
                      <span className="font-bold text-amber-400 text-sm">{simResult.dias_descanso} d</span>
                    </div>

                    <div className="p-2 rounded-lg bg-card/60 border border-border/70">
                      <span className="text-muted-foreground block">Festivos Exentos</span>
                      <span className="font-bold text-indigo-400 text-sm">{simResult.dias_festivos} d</span>
                    </div>
                  </div>

                  {/* Saldo Resultante */}
                  <div className="flex items-center justify-between pt-1 border-t border-border/50 text-[11px]">
                    <span className="text-muted-foreground">
                      Saldo actual: <strong className="text-foreground">{simResult.saldo_vacaciones_disponible} d</strong>
                    </span>
                    <span className="text-muted-foreground">
                      Saldo restante proyectado:{' '}
                      <strong
                        className={
                          (simResult.saldo_restante_estimado ?? 0) < 0
                            ? 'text-rose-400 font-bold'
                            : 'text-emerald-400 font-bold'
                        }
                      >
                        {simResult.saldo_restante_estimado} d
                      </strong>
                    </span>
                  </div>

                  {(simResult.saldo_restante_estimado ?? 0) < 0 && (
                    <div className="p-2 rounded-lg border border-rose-500/40 bg-rose-500/10 text-rose-300 text-[11px] flex items-center gap-1.5">
                      <AlertTriangle className="h-4 w-4 shrink-0 text-rose-400" />
                      <span>
                        ¡Atención! La solicitud requiere {simResult.dias_efectivos} días hábiles pero el saldo disponible es de solo {simResult.saldo_vacaciones_disponible} días.
                      </span>
                    </div>
                  )}

                  {/* Pills de Detalle Día por Día */}
                  <div className="space-y-1">
                    <span className="text-[10px] uppercase font-semibold text-muted-foreground">
                      Desglose Día por Día
                    </span>
                    <div className="flex flex-wrap gap-1 max-h-24 overflow-y-auto p-1 bg-background/50 rounded border border-border/60">
                      {simResult.desglose.map((d, i) => (
                        <span
                          key={i}
                          className={`text-[10px] px-1.5 py-0.5 rounded font-mono ${
                            d.es_laboral
                              ? 'bg-sky-500/15 text-sky-400 border border-sky-500/30'
                              : d.es_descanso
                              ? 'bg-muted text-muted-foreground border border-border/60'
                              : 'bg-purple-500/15 text-purple-400 border border-purple-500/30'
                          }`}
                          title={
                            d.es_laboral
                              ? 'Día Laboral (se descuenta)'
                              : d.es_descanso
                              ? 'Día de Descanso Semanal (no se descuenta)'
                              : 'Día Festivo Oficial (no se descuenta)'
                          }
                        >
                          {d.fecha.substring(5)} ({d.dia_nombre.substring(0, 3)}):{' '}
                          {d.es_laboral ? 'Laboral' : d.es_descanso ? 'Descanso' : 'Festivo'}
                        </span>
                      ))}
                    </div>
                  </div>
                </div>
              ) : null}

              {/* Motivo */}
              <div className="space-y-1.5">
                <label className="font-semibold text-foreground">
                  Motivo <span className="text-rose-500">*</span>
                </label>
                <input
                  type="text"
                  value={reqMotivo}
                  onChange={e => setReqMotivo(e.target.value)}
                  required
                  placeholder="Ej. Vacaciones Anuales, Periodo Decembrino..."
                  className="w-full rounded-lg border border-border/80 bg-background px-3 py-2 text-xs text-foreground focus:border-primary focus:outline-none"
                />
              </div>

              {/* Observaciones */}
              <div className="space-y-1.5">
                <label className="font-semibold text-foreground">Observaciones (Opcional)</label>
                <textarea
                  rows={2}
                  value={reqObservaciones}
                  onChange={e => setReqObservaciones(e.target.value)}
                  placeholder="Notas internas de auditoría o autorización de jefatura..."
                  className="w-full rounded-lg border border-border/80 bg-background px-3 py-2 text-xs text-foreground focus:border-primary focus:outline-none"
                />
              </div>

              {/* Botones de acción */}
              <div className="flex items-center justify-end gap-2 pt-2 border-t border-border/70">
                <Button
                  type="button"
                  variant="outline"
                  onClick={() => setIsRequestOpen(false)}
                  disabled={isSubmitting}
                >
                  Cancelar
                </Button>
                <Button
                  type="submit"
                  disabled={
                    isSubmitting ||
                    !selectedUserId ||
                    (simResult !== null && (simResult.saldo_restante_estimado ?? 0) < 0)
                  }
                  className="bg-primary text-primary-foreground"
                >
                  {isSubmitting ? 'Registrando...' : 'Aprobar & Descontar Vacaciones'}
                </Button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Modal: Kárdex Completo de Vacaciones */}
      {isKardexOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/70 backdrop-blur-sm animate-fade-in">
          <div className="relative w-full max-w-3xl rounded-2xl border border-border/90 bg-card p-6 shadow-2xl space-y-4 max-h-[90vh] overflow-y-auto">
            <div className="flex items-center justify-between pb-3 border-b border-border/70">
              <div className="flex items-center gap-2">
                <FileText className="h-5 w-5 text-primary" />
                <h3 className="text-base font-bold text-foreground">
                  Kárdex Histórico de Vacaciones & Antigüedad
                </h3>
              </div>
              <button
                onClick={() => setIsKardexOpen(false)}
                className="text-muted-foreground hover:text-foreground text-sm font-bold"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            {loadingKardex ? (
              <div className="text-center py-12 text-xs text-muted-foreground">
                <RefreshCw className="h-6 w-6 animate-spin mx-auto mb-2 text-primary" />
                Cargando expediente del colaborador...
              </div>
            ) : kardexData ? (
              <div className="space-y-5 text-xs">
                {/* Resumen del Colaborador */}
                <div className="p-4 rounded-xl border border-border/80 bg-muted/20 grid grid-cols-2 sm:grid-cols-4 gap-3">
                  <div>
                    <span className="text-[10px] text-muted-foreground uppercase font-semibold">Colaborador</span>
                    <div className="font-bold text-foreground">{kardexData.employee_name}</div>
                    <div className="text-[11px] text-primary font-mono">PIN {kardexData.employee_pin}</div>
                  </div>

                  <div>
                    <span className="text-[10px] text-muted-foreground uppercase font-semibold">Antigüedad</span>
                    <div className="font-bold text-foreground">{kardexData.antiguedad_texto}</div>
                    <div className="text-[11px] text-muted-foreground">Alta: {kardexData.fecha_alta}</div>
                  </div>

                  <div>
                    <span className="text-[10px] text-muted-foreground uppercase font-semibold">Saldo Disponible</span>
                    <div className="text-lg font-bold text-emerald-400">
                      {kardexData.saldo_disponible} d
                    </div>
                    <div className="text-[11px] text-muted-foreground">
                      de {kardexData.dias_totales_derecho} d ganados
                    </div>
                  </div>

                  <div>
                    <span className="text-[10px] text-muted-foreground uppercase font-semibold">Prima Vacacional Estimada</span>
                    <div className="text-lg font-bold text-foreground font-mono">
                      {kardexData.prima_vacacional_estimada ? `$${Number(kardexData.prima_vacacional_estimada).toLocaleString('es-MX', { minimumFractionDigits: 2 })}` : '-'}
                    </div>
                    <div className="text-[11px] text-muted-foreground">25% sobre saldo de ley</div>
                  </div>
                </div>

                {/* Tabla de Periodos Anuales de Aniversario */}
                <div className="space-y-2">
                  <div className="flex items-center gap-2 font-bold text-foreground">
                    <Calendar className="h-4 w-4 text-primary" />
                    <span>Periodos de Aniversario Cumplidos</span>
                  </div>

                  <div className="rounded-lg border border-border/70 overflow-hidden">
                    <Table>
                      <TableHeader>
                        <TableRow className="border-b border-border/70 bg-muted/30">
                          <TableHead className="text-xs">Periodo</TableHead>
                          <TableHead className="text-xs">Vigencia Anual</TableHead>
                          <TableHead className="text-center text-xs">Derecho</TableHead>
                          <TableHead className="text-center text-xs">Gozados</TableHead>
                          <TableHead className="text-center text-xs">Saldo</TableHead>
                          <TableHead className="text-center text-xs">Estado</TableHead>
                        </TableRow>
                      </TableHeader>
                      <TableBody>
                        {kardexData.periodos.length === 0 ? (
                          <TableRow>
                            <TableCell colSpan={6} className="text-center py-6 text-muted-foreground">
                              El colaborador aún no cumple su primer año de aniversario para devengar vacaciones.
                            </TableCell>
                          </TableRow>
                        ) : (
                          kardexData.periodos.map(p => (
                            <TableRow key={p.numero_periodo} className="border-b border-border/40">
                              <TableCell className="font-bold text-foreground">
                                Año {p.numero_periodo}
                              </TableCell>
                              <TableCell className="font-mono text-[11px] text-muted-foreground">
                                {p.fecha_inicio_periodo} al {p.fecha_fin_periodo}
                              </TableCell>
                              <TableCell className="text-center font-bold text-foreground">
                                {p.dias_derecho} d
                              </TableCell>
                              <TableCell className="text-center text-muted-foreground">
                                {p.dias_disfrutados} d
                              </TableCell>
                              <TableCell className="text-center font-bold text-primary">
                                {p.dias_saldo} d
                              </TableCell>
                              <TableCell className="text-center">
                                <Badge
                                  className={`text-[10px] px-1.5 py-0.2 ${
                                    p.estado_periodo === 'vigente'
                                      ? 'bg-emerald-500/15 text-emerald-400 border border-emerald-500/30'
                                      : p.estado_periodo === 'agotado'
                                      ? 'bg-muted text-muted-foreground border border-border/60'
                                      : 'bg-rose-500/15 text-rose-400 border border-rose-500/30'
                                  }`}
                                >
                                  {p.estado_periodo.toUpperCase()}
                                </Badge>
                              </TableCell>
                            </TableRow>
                          ))
                        )}
                      </TableBody>
                    </Table>
                  </div>
                </div>

                {/* Historial de Solicitudes y Vacaciones Tomadas */}
                <div className="space-y-2">
                  <div className="flex items-center gap-2 font-bold text-foreground">
                    <Clock className="h-4 w-4 text-primary" />
                    <span>Historial de Ausencias por Vacaciones</span>
                  </div>

                  <div className="rounded-lg border border-border/70 overflow-hidden">
                    <Table>
                      <TableHeader>
                        <TableRow className="border-b border-border/70 bg-muted/30">
                          <TableHead className="text-xs">Fechas</TableHead>
                          <TableHead className="text-center text-xs">Días Hábiles</TableHead>
                          <TableHead className="text-center text-xs">Descansos Exentos</TableHead>
                          <TableHead className="text-xs">Motivo</TableHead>
                          <TableHead className="text-xs">Aprobado Por</TableHead>
                          <TableHead className="text-center text-xs">Estatus</TableHead>
                        </TableRow>
                      </TableHeader>
                      <TableBody>
                        {kardexData.historial_vacaciones.length === 0 ? (
                          <TableRow>
                            <TableCell colSpan={6} className="text-center py-6 text-muted-foreground">
                              Sin registros históricos de vacaciones tomadas.
                            </TableCell>
                          </TableRow>
                        ) : (
                          kardexData.historial_vacaciones.map(h => (
                            <TableRow key={h.id} className="border-b border-border/40">
                              <TableCell className="font-mono text-[11px] text-foreground">
                                {h.fecha_inicio} al {h.fecha_fin}
                              </TableCell>
                              <TableCell className="text-center font-bold text-primary">
                                {h.dias_duracion} d
                              </TableCell>
                              <TableCell className="text-center text-amber-400">
                                {h.dias_descanso ?? 0} d
                              </TableCell>
                              <TableCell className="text-muted-foreground">{h.motivo}</TableCell>
                              <TableCell className="text-muted-foreground">{h.aprobado_por || h.registrado_por}</TableCell>
                              <TableCell className="text-center">
                                <Badge className="bg-emerald-500/15 text-emerald-400 border border-emerald-500/30 text-[10px]">
                                  {h.status.toUpperCase()}
                                </Badge>
                              </TableCell>
                            </TableRow>
                          ))
                        )}
                      </TableBody>
                    </Table>
                  </div>
                </div>
              </div>
            ) : null}
          </div>
        </div>
      )}

      {/* Modal: Tabla Oficial de Vacaciones México */}
      {isTableModalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/70 backdrop-blur-sm animate-fade-in">
          <div className="relative w-full max-w-2xl rounded-2xl border border-border/90 bg-card p-6 shadow-2xl space-y-4 max-h-[90vh] overflow-y-auto">
            <div className="flex items-center justify-between pb-3 border-b border-border/70">
              <div className="flex items-center gap-2">
                <Sun className="h-5 w-5 text-amber-400" />
                <h3 className="text-base font-bold text-foreground">
                  Tabla Oficial de Vacaciones en México
                </h3>
              </div>
              <button
                onClick={() => setIsTableModalOpen(false)}
                className="text-muted-foreground hover:text-foreground text-sm font-bold"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            <div className="space-y-4 text-xs">
              {/* Resumen Normativo */}
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div className="p-3 rounded-xl border border-primary/30 bg-primary/5 space-y-1">
                  <div className="flex items-center gap-1.5 font-bold text-primary">
                    <ShieldCheck className="h-4 w-4" />
                    <span>Días Laborables Exclusivos</span>
                  </div>
                  <p className="text-[11px] text-muted-foreground">
                    Los días de descanso semanal fijados en el horario del trabajador (ej. sábado y domingo) y los días festivos obligatorios no se descuentan de las vacaciones.
                  </p>
                </div>

                <div className="p-3 rounded-xl border border-amber-500/30 bg-amber-500/5 space-y-1">
                  <div className="flex items-center gap-1.5 font-bold text-amber-400">
                    <DollarSign className="h-4 w-4" />
                    <span>Prima Vacacional</span>
                  </div>
                  <p className="text-[11px] text-muted-foreground">
                    El colaborador tiene derecho a una prima no menor del 25% sobre los salarios que le correspondan durante el periodo de vacaciones.
                  </p>
                </div>
              </div>

              {/* Escala Oficial de Días */}
              <div className="rounded-xl border border-border/80 overflow-hidden">
                <Table>
                  <TableHeader>
                    <TableRow className="border-b border-border/80 bg-muted/30">
                      <TableHead className="font-bold text-xs">Años de Servicio (Antigüedad)</TableHead>
                      <TableHead className="text-center font-bold text-xs">Días Laborables de Vacaciones</TableHead>
                      <TableHead className="text-center font-bold text-xs">Prima Vacacional</TableHead>
                      <TableHead className="text-center font-bold text-xs">Incremento</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {[
                      { anios: '1 año', dias: 12, inc: '+12 días base' },
                      { anios: '2 años', dias: 14, inc: '+2 días' },
                      { anios: '3 años', dias: 16, inc: '+2 días' },
                      { anios: '4 años', dias: 18, inc: '+2 días' },
                      { anios: '5 años', dias: 20, inc: '+2 días' },
                      { anios: '6 a 10 años', dias: 22, inc: '+2 días por quinquenio' },
                      { anios: '11 a 15 años', dias: 24, inc: '+2 días por quinquenio' },
                      { anios: '16 a 20 años', dias: 26, inc: '+2 días por quinquenio' },
                      { anios: '21 a 25 años', dias: 28, inc: '+2 días por quinquenio' },
                      { anios: '26 a 30 años', dias: 30, inc: '+2 días por quinquenio' },
                      { anios: '31 a 35 años', dias: 32, inc: '+2 días por quinquenio' },
                      { anios: '36 años en adelante', dias: 34, inc: '+2 días por quinquenio' },
                    ].map((row, idx) => (
                      <TableRow key={idx} className="border-b border-border/40 hover:bg-muted/20">
                        <TableCell className="font-semibold text-foreground">{row.anios}</TableCell>
                        <TableCell className="text-center font-bold text-primary font-mono text-xs">
                          {row.dias} días hábiles
                        </TableCell>
                        <TableCell className="text-center font-semibold text-amber-400">
                          25% mín.
                        </TableCell>
                        <TableCell className="text-center text-[11px] text-muted-foreground">
                          {row.inc}
                        </TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </div>

              {/* Notas de Gestión */}
              <div className="p-3 rounded-lg border border-border/70 bg-muted/20 text-[11px] text-muted-foreground space-y-1">
                <span className="font-bold text-foreground block">Políticas de Prescripción y Concesión:</span>
                <p>
                  1. Las vacaciones no pueden compensarse con una remuneración mientras persista la relación de trabajo.
                </p>
                <p>
                  2. El derecho debe disfrutarse dentro de los 18 meses siguientes a la fecha en que se genera cada aniversario de trabajo.
                </p>
              </div>

              <div className="flex justify-end pt-2">
                <Button variant="outline" onClick={() => setIsTableModalOpen(false)}>
                  Entendido / Cerrar
                </Button>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Modal Importador de Vacaciones Restantes & Saldos Iniciales */}
      <VacationImportModal
        open={isImportModalOpen}
        onClose={() => setIsImportModalOpen(false)}
        onSuccess={loadData}
      />
    </div>
  );
};
