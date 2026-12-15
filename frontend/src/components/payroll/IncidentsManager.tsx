import React, { useState, useEffect, useMemo } from 'react';
import {
  FileText,
  Plus,
  Search,
  Filter,
  Trash2,
  Calendar,
  AlertCircle,
  AlertTriangle,
  CheckCircle2,
  ShieldCheck,
  ShieldAlert,
  Hospital,
  Sun,
  Clock,
  UserCheck,
  RefreshCw,
  X,
  FileCheck,
} from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import { Switch } from '@/components/ui/switch';
import {
  Table,
  TableHeader,
  TableBody,
  TableHead,
  TableRow,
  TableCell,
} from '@/components/ui/table';
import {
  getIncidentCatalog,
  getIncidents,
  createIncident,
  deleteIncident,
  calculateIncidentDays,
} from '@/api/incidents';
import { getUsers } from '@/api/users';
import type {
  IncidentCatalogItem,
  EmployeeIncident,
  EmployeeIncidentCreate,
  BiometricUser,
  IncidentDaysCalculationResponse,
} from '@/types';

export const IncidentsManager: React.FC = () => {
  const [incidents, setIncidents] = useState<EmployeeIncident[]>([]);
  const [catalog, setCatalog] = useState<IncidentCatalogItem[]>([]);
  const [users, setUsers] = useState<BiometricUser[]>([]);
  const [loading, setLoading] = useState(true);
  const [isCreateOpen, setIsCreateOpen] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [feedbackMessage, setFeedbackMessage] = useState<{ type: 'success' | 'error'; text: string } | null>(null);

  // Filtros
  const [selectedCategory, setSelectedCategory] = useState<string>('all');
  const [searchTerm, setSearchTerm] = useState('');
  const [filterUserId, setFilterUserId] = useState<string>('');

  // Formulario de nueva incidencia
  const [formUserId, setFormUserId] = useState('');
  const [formTipo, setFormTipo] = useState('incapacidad_enfermedad_general');
  const [formFechaInicio, setFormFechaInicio] = useState(new Date().toISOString().substring(0, 10));
  const [formFechaFin, setFormFechaFin] = useState(new Date().toISOString().substring(0, 10));
  const [formFolioImss, setFormFolioImss] = useState('');
  const [formRamoSeguro, setFormRamoSeguro] = useState('enfermedad_general');
  const [formControlIncapacidad, setFormControlIncapacidad] = useState('inicial');
  const [formConGoce, setFormConGoce] = useState(false);
  const [formMotivo, setFormMotivo] = useState('');
  const [formDiagnostico, setFormDiagnostico] = useState('');
  const [formError, setFormError] = useState<string | null>(null);

  // Cómputo inteligente de días según horario y turno del trabajador
  const [daysCalc, setDaysCalc] = useState<IncidentDaysCalculationResponse | null>(null);
  const [isCalculatingDays, setIsCalculatingDays] = useState(false);

  useEffect(() => {
    if (!formUserId || !formFechaInicio || !formFechaFin || formFechaFin < formFechaInicio) {
      setDaysCalc(null);
      return;
    }
    let active = true;
    setIsCalculatingDays(true);
    calculateIncidentDays(formUserId, formFechaInicio, formFechaFin, formTipo)
      .then(res => {
        if (active) setDaysCalc(res);
      })
      .catch(() => {
        if (active) setDaysCalc(null);
      })
      .finally(() => {
        if (active) setIsCalculatingDays(false);
      });
    return () => {
      active = false;
    };
  }, [formUserId, formFechaInicio, formFechaFin, formTipo]);

  const loadData = async () => {
    setLoading(true);
    try {
      const [catData, incData, usersData] = await Promise.all([
        getIncidentCatalog(),
        getIncidents(),
        getUsers(),
      ]);
      setCatalog(catData);
      setIncidents(incData);
      setUsers(usersData.items);
    } catch (err: any) {
      setFeedbackMessage({
        type: 'error',
        text: err?.message || 'Error al cargar el catálogo de incidencias.',
      });
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, []);

  // Sincronizar defaults cuando cambia el tipo de incidencia
  const selectedCatalogItem = useMemo(() => {
    return catalog.find(c => c.codigo === formTipo);
  }, [catalog, formTipo]);

  const handleTipoChange = (newTipo: string) => {
    setFormTipo(newTipo);
    const item = catalog.find(c => c.codigo === newTipo);
    if (item) {
      setFormConGoce(item.con_goce_sueldo);
      if (item.ramo_seguro_default) {
        setFormRamoSeguro(item.ramo_seguro_default);
      }
    }
  };

  // Cálculo de días en formulario
  const formDiasDuracion = useMemo(() => {
    if (!formFechaInicio || !formFechaFin) return 1;
    const d1 = new Date(formFechaInicio);
    const d2 = new Date(formFechaFin);
    const diffTime = d2.getTime() - d1.getTime();
    const diffDays = Math.ceil(diffTime / (1000 * 60 * 60 * 24)) + 1;
    return diffDays > 0 ? diffDays : 0;
  }, [formFechaInicio, formFechaFin]);

  const handleCreateIncident = async (e: React.FormEvent) => {
    e.preventDefault();
    setFormError(null);

    if (!formUserId) {
      setFormError('Por favor selecciona un colaborador.');
      return;
    }

    if (formDiasDuracion <= 0) {
      setFormError('La fecha fin no puede ser anterior a la fecha de inicio.');
      return;
    }

    if (!formMotivo.trim()) {
      setFormError('El motivo o justificación de la incidencia es obligatorio.');
      return;
    }

    // Validación estricta para Incapacidades IMSS
    const isMedicalLeave = formTipo.startsWith('incapacidad');
    if (isMedicalLeave && (!formFolioImss || !formFolioImss.trim())) {
      setFormError('El Número de Incapacidad del IMSS (Folio oficial) es estrictamente obligatorio para registrar incapacidades médicas.');
      return;
    }

    setIsSubmitting(true);
    try {
      const payload: EmployeeIncidentCreate = {
        biometric_user_id: formUserId,
        tipo_incidencia: formTipo,
        fecha_inicio: formFechaInicio,
        fecha_fin: formFechaFin,
        numero_incapacidad_imss: isMedicalLeave ? formFolioImss.trim().toUpperCase() : null,
        ramo_seguro: isMedicalLeave ? formRamoSeguro : null,
        control_incapacidad: isMedicalLeave ? formControlIncapacidad : null,
        porcentaje_subsidio: selectedCatalogItem?.porcentaje_subsidio || null,
        con_goce_sueldo: formConGoce,
        descuenta_septimo_dia: selectedCatalogItem?.descuenta_septimo_dia || false,
        motivo: formMotivo.trim(),
        diagnostico: formDiagnostico.trim() || null,
        status: 'aprobado',
      };

      await createIncident(payload);
      setFeedbackMessage({
        type: 'success',
        text: `Incidencia registrada exitosamente. Las asistencias del colaborador fueron recalculadas automáticamente.`,
      });
      setIsCreateOpen(false);
      resetForm();
      await loadData();
    } catch (err: any) {
      setFormError(err?.data?.detail || err?.message || 'Error al guardar la incidencia.');
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleDelete = async (incident: EmployeeIncident) => {
    const confirmText = incident.numero_incapacidad_imss
      ? `¿Deseas eliminar la incapacidad IMSS con Folio ${incident.numero_incapacidad_imss}?`
      : `¿Deseas eliminar la incidencia de ${incident.employee_name}?`;

    if (!window.confirm(`${confirmText}\n\nLas asistencias de las fechas afectadas serán recalculadas automáticamente.`)) {
      return;
    }

    try {
      await deleteIncident(incident.id);
      setFeedbackMessage({
        type: 'success',
        text: 'Incidencia eliminada y asistencias del colaborador recalculadas exitosamente.',
      });
      await loadData();
    } catch (err: any) {
      setFeedbackMessage({
        type: 'error',
        text: err?.data?.detail || err?.message || 'Error al eliminar la incidencia.',
      });
    }
  };

  const resetForm = () => {
    setFormUserId('');
    setFormTipo('incapacidad_enfermedad_general');
    setFormFechaInicio(new Date().toISOString().substring(0, 10));
    setFormFechaFin(new Date().toISOString().substring(0, 10));
    setFormFolioImss('');
    setFormRamoSeguro('enfermedad_general');
    setFormControlIncapacidad('inicial');
    setFormConGoce(false);
    setFormMotivo('');
    setFormDiagnostico('');
    setFormError(null);
  };

  // Filtrado de incidencias
  const filteredIncidents = useMemo(() => {
    return incidents.filter(inc => {
      // Categoría
      if (selectedCategory === 'incapacidades' && !inc.tipo_incidencia.startsWith('incapacidad')) return false;
      if (selectedCategory === 'faltas' && !inc.tipo_incidencia.startsWith('falta')) return false;
      if (selectedCategory === 'vacaciones' && inc.tipo_incidencia !== 'vacaciones') return false;
      if (selectedCategory === 'permisos' && !inc.tipo_incidencia.startsWith('permiso')) return false;

      // Colaborador
      if (filterUserId && inc.biometric_user_id !== filterUserId) return false;

      // Término de búsqueda
      if (searchTerm) {
        const term = searchTerm.toLowerCase();
        const matchesPin = inc.employee_pin?.toLowerCase().includes(term);
        const matchesName = inc.employee_name?.toLowerCase().includes(term);
        const matchesFolio = inc.numero_incapacidad_imss?.toLowerCase().includes(term);
        const matchesMotivo = inc.motivo?.toLowerCase().includes(term);
        if (!matchesPin && !matchesName && !matchesFolio && !matchesMotivo) return false;
      }

      return true;
    });
  }, [incidents, selectedCategory, filterUserId, searchTerm]);

  // KPIs
  const totalIncapacidades = useMemo(() => {
    return incidents.filter(i => i.tipo_incidencia.startsWith('incapacidad')).length;
  }, [incidents]);

  const totalVacaciones = useMemo(() => {
    return incidents.filter(i => i.tipo_incidencia === 'vacaciones').length;
  }, [incidents]);

  const totalFaltasInjustificadas = useMemo(() => {
    return incidents.filter(i => i.tipo_incidencia === 'falta_injustificada').length;
  }, [incidents]);

  const totalFaltasJustificadas = useMemo(() => {
    return incidents.filter(i => i.tipo_incidencia.includes('justificada') || i.tipo_incidencia.startsWith('permiso')).length;
  }, [incidents]);

  const getTipoBadge = (tipo: string, folio?: string | null) => {
    switch (tipo) {
      case 'incapacidad_riesgo_trabajo':
        return (
          <Badge className="bg-amber-500/15 text-amber-400 border border-amber-500/30 flex items-center gap-1 font-semibold text-[11px]">
            <ShieldAlert className="h-3 w-3 text-amber-400" />
            Incapacidad Riesgo Trabajo (100%)
          </Badge>
        );
      case 'incapacidad_enfermedad_general':
        return (
          <Badge className="bg-orange-500/15 text-orange-400 border border-orange-500/30 flex items-center gap-1 font-semibold text-[11px]">
            <Hospital className="h-3 w-3 text-orange-400" />
            Incapacidad Enf. General (60%)
          </Badge>
        );
      case 'incapacidad_maternidad':
        return (
          <Badge className="bg-pink-500/15 text-pink-400 border border-pink-500/30 flex items-center gap-1 font-semibold text-[11px]">
            <Hospital className="h-3 w-3 text-pink-400" />
            Incapacidad Maternidad (100%)
          </Badge>
        );
      case 'vacaciones':
        return (
          <Badge className="bg-sky-500/15 text-sky-400 border border-sky-500/30 flex items-center gap-1 font-semibold text-[11px]">
            <Sun className="h-3 w-3 text-sky-400" />
            Vacaciones
          </Badge>
        );
      case 'falta_injustificada':
        return (
          <Badge variant="destructive" className="flex items-center gap-1 font-semibold text-[11px]">
            <AlertCircle className="h-3 w-3" />
            Falta Injustificada (Default)
          </Badge>
        );
      case 'falta_justificada_con_sueldo':
        return (
          <Badge className="bg-emerald-500/15 text-emerald-400 border border-emerald-500/30 flex items-center gap-1 font-semibold text-[11px]">
            <UserCheck className="h-3 w-3 text-emerald-400" />
            Falta Justificada (C/Goce)
          </Badge>
        );
      case 'falta_justificada_sin_sueldo':
        return (
          <Badge className="bg-slate-500/15 text-slate-300 border border-slate-500/30 flex items-center gap-1 font-semibold text-[11px]">
            Falta Justificada (S/Goce)
          </Badge>
        );
      case 'permiso_con_sueldo':
        return (
          <Badge className="bg-indigo-500/15 text-indigo-400 border border-indigo-500/30 flex items-center gap-1 font-semibold text-[11px]">
            <FileCheck className="h-3 w-3 text-indigo-400" />
            Permiso Con Goce
          </Badge>
        );
      case 'permiso_sin_sueldo':
        return (
          <Badge className="bg-slate-500/15 text-slate-300 border border-slate-500/30 flex items-center gap-1 font-semibold text-[11px]">
            Permiso Sin Goce
          </Badge>
        );
      case 'suspension':
        return (
          <Badge variant="destructive" className="bg-red-950/40 text-red-400 border border-red-800/40 text-[11px]">
            Suspensión Disciplinaria
          </Badge>
        );
      default:
        return <Badge variant="outline">{tipo.replace('_', ' ')}</Badge>;
    }
  };

  return (
    <div className="space-y-6">
      {/* Toast de notificación */}
      {feedbackMessage && (
        <div
          className={`p-3 rounded-xl border flex items-center justify-between text-xs font-medium animate-fade-in ${
            feedbackMessage.type === 'success'
              ? 'bg-emerald-500/10 border-emerald-500/30 text-emerald-300'
              : 'bg-rose-500/10 border-rose-500/30 text-rose-300'
          }`}
        >
          <div className="flex items-center gap-2">
            {feedbackMessage.type === 'success' ? (
              <CheckCircle2 className="h-4 w-4 text-emerald-400" />
            ) : (
              <AlertCircle className="h-4 w-4 text-rose-400" />
            )}
            <span>{feedbackMessage.text}</span>
          </div>
          <button
            onClick={() => setFeedbackMessage(null)}
            className="text-muted-foreground hover:text-foreground text-sm font-bold"
          >
            ×
          </button>
        </div>
      )}

      {/* Top Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <div className="flex items-center space-x-2.5">
            <ShieldCheck className="h-5 w-5 text-primary" />
            <h2 className="text-xl font-bold tracking-tight text-foreground">
              Catálogo e Incidencias Normativas LFT / IMSS
            </h2>
          </div>
          <p className="text-xs text-muted-foreground mt-1">
            Gestión de Incapacidades médicas con Folio IMSS oficial, Faltas Justificadas/Injustificadas (default), Permisos y Vacaciones
          </p>
        </div>

        <div className="flex items-center space-x-2">
          <Button
            variant="outline"
            size="sm"
            onClick={loadData}
            disabled={loading}
            className="h-8 text-xs flex items-center gap-1.5"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
            <span>Actualizar</span>
          </Button>

          <Button
            size="sm"
            onClick={() => {
              resetForm();
              setIsCreateOpen(true);
            }}
            className="h-8 text-xs flex items-center gap-1.5 bg-primary hover:bg-primary/90 text-primary-foreground font-semibold shadow-md shadow-primary/20"
          >
            <Plus className="h-3.5 w-3.5" />
            <span>Registrar Incidencia</span>
          </Button>
        </div>
      </div>

      {/* KPIs Ribbon */}
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
        <div className="rounded-xl border border-border/80 bg-card/60 p-3.5">
          <div className="flex items-center justify-between">
            <span className="text-[10px] text-muted-foreground uppercase font-semibold">Incapacidades IMSS</span>
            <Hospital className="h-4 w-4 text-amber-400" />
          </div>
          <div className="text-xl font-bold font-mono text-amber-400 mt-1">
            {totalIncapacidades}
          </div>
          <span className="text-[10px] text-muted-foreground">Con Folio oficial IMSS</span>
        </div>

        <div className="rounded-xl border border-border/80 bg-card/60 p-3.5">
          <div className="flex items-center justify-between">
            <span className="text-[10px] text-muted-foreground uppercase font-semibold">Vacaciones Ley</span>
            <Sun className="h-4 w-4 text-sky-400" />
          </div>
          <div className="text-xl font-bold font-mono text-sky-400 mt-1">
            {totalVacaciones}
          </div>
          <span className="text-[10px] text-muted-foreground">Vacaciones remuneradas</span>
        </div>

        <div className="rounded-xl border border-border/80 bg-card/60 p-3.5">
          <div className="flex items-center justify-between">
            <span className="text-[10px] text-muted-foreground uppercase font-semibold">Faltas Injustificadas</span>
            <AlertCircle className="h-4 w-4 text-rose-400" />
          </div>
          <div className="text-xl font-bold font-mono text-rose-400 mt-1">
            {totalFaltasInjustificadas}
          </div>
          <span className="text-[10px] text-muted-foreground">Asignadas por omisión</span>
        </div>

        <div className="rounded-xl border border-border/80 bg-card/60 p-3.5">
          <div className="flex items-center justify-between">
            <span className="text-[10px] text-muted-foreground uppercase font-semibold">Permisos & Justificaciones</span>
            <FileCheck className="h-4 w-4 text-emerald-400" />
          </div>
          <div className="text-xl font-bold font-mono text-emerald-400 mt-1">
            {totalFaltasJustificadas}
          </div>
          <span className="text-[10px] text-muted-foreground">Con / Sin goce de sueldo</span>
        </div>
      </div>

      {/* Barra de Filtros y Búsqueda */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between p-3 rounded-xl border border-border/80 bg-card/50 gap-3">
        {/* Filtro por Categorías Pills */}
        <div className="flex items-center space-x-1 overflow-x-auto pb-1 sm:pb-0">
          <button
            onClick={() => setSelectedCategory('all')}
            className={`px-3 py-1.5 text-xs font-semibold rounded-lg transition-colors ${
              selectedCategory === 'all'
                ? 'bg-primary text-primary-foreground'
                : 'text-muted-foreground hover:bg-muted/40'
            }`}
          >
            Todas ({incidents.length})
          </button>
          <button
            onClick={() => setSelectedCategory('incapacidades')}
            className={`px-3 py-1.5 text-xs font-semibold rounded-lg transition-colors flex items-center gap-1 ${
              selectedCategory === 'incapacidades'
                ? 'bg-amber-500/20 text-amber-300 border border-amber-500/40'
                : 'text-muted-foreground hover:bg-muted/40'
            }`}
          >
            <Hospital className="h-3 w-3" />
            Incapacidades IMSS ({totalIncapacidades})
          </button>
          <button
            onClick={() => setSelectedCategory('vacaciones')}
            className={`px-3 py-1.5 text-xs font-semibold rounded-lg transition-colors flex items-center gap-1 ${
              selectedCategory === 'vacaciones'
                ? 'bg-sky-500/20 text-sky-300 border border-sky-500/40'
                : 'text-muted-foreground hover:bg-muted/40'
            }`}
          >
            <Sun className="h-3 w-3" />
            Vacaciones ({totalVacaciones})
          </button>
          <button
            onClick={() => setSelectedCategory('faltas')}
            className={`px-3 py-1.5 text-xs font-semibold rounded-lg transition-colors flex items-center gap-1 ${
              selectedCategory === 'faltas'
                ? 'bg-rose-500/20 text-rose-300 border border-rose-500/40'
                : 'text-muted-foreground hover:bg-muted/40'
            }`}
          >
            <AlertCircle className="h-3 w-3" />
            Faltas ({totalFaltasInjustificadas})
          </button>
          <button
            onClick={() => setSelectedCategory('permisos')}
            className={`px-3 py-1.5 text-xs font-semibold rounded-lg transition-colors flex items-center gap-1 ${
              selectedCategory === 'permisos'
                ? 'bg-emerald-500/20 text-emerald-300 border border-emerald-500/40'
                : 'text-muted-foreground hover:bg-muted/40'
            }`}
          >
            <FileCheck className="h-3 w-3" />
            Permisos ({totalFaltasJustificadas})
          </button>
        </div>

        {/* Búsqueda */}
        <div className="flex items-center space-x-2">
          <div className="relative w-full sm:w-64">
            <Search className="absolute left-2.5 top-2.5 h-3.5 w-3.5 text-muted-foreground" />
            <input
              type="text"
              placeholder="Buscar por Folio IMSS, colaborador..."
              value={searchTerm}
              onChange={e => setSearchTerm(e.target.value)}
              className="w-full rounded-lg border border-border/80 bg-background pl-8 pr-3 py-1.5 text-xs text-foreground placeholder:text-muted-foreground focus:border-primary focus:outline-none focus:ring-1 focus:ring-primary"
            />
          </div>
        </div>
      </div>

      {/* Tabla de Incidencias Registradas */}
      <div className="rounded-2xl border border-border/80 bg-card overflow-hidden shadow-sm">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>PIN</TableHead>
              <TableHead>Colaborador</TableHead>
              <TableHead>Tipo de Incidencia</TableHead>
              <TableHead className="text-center">Periodo (Fechas)</TableHead>
              <TableHead className="text-center">Días</TableHead>
              <TableHead className="text-center">Folio IMSS</TableHead>
              <TableHead className="text-center">Goce Sueldo</TableHead>
              <TableHead>Motivo / Diagnóstico</TableHead>
              <TableHead>Registrado Por</TableHead>
              <TableHead className="text-right">Acción</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {loading ? (
              <TableRow>
                <TableCell colSpan={10} className="h-32 text-center text-xs text-muted-foreground">
                  <div className="flex items-center justify-center gap-2">
                    <RefreshCw className="h-4 w-4 animate-spin text-primary" />
                    <span>Cargando incidencias oficiales...</span>
                  </div>
                </TableCell>
              </TableRow>
            ) : filteredIncidents.length === 0 ? (
              <TableRow>
                <TableCell colSpan={10} className="h-32 text-center text-xs text-muted-foreground">
                  No se encontraron incidencias registradas con los criterios seleccionados.
                </TableCell>
              </TableRow>
            ) : (
              filteredIncidents.map(inc => (
                <TableRow key={inc.id} className="hover:bg-muted/40 font-mono text-xs">
                  <TableCell className="font-semibold text-foreground">
                    {inc.employee_pin}
                  </TableCell>
                  <TableCell className="font-sans font-medium text-foreground">
                    {inc.employee_name || `PIN ${inc.employee_pin}`}
                  </TableCell>
                  <TableCell>
                    {getTipoBadge(inc.tipo_incidencia, inc.numero_incapacidad_imss)}
                  </TableCell>
                  <TableCell className="text-center text-muted-foreground text-[11px]">
                    {inc.fecha_inicio} al {inc.fecha_fin}
                  </TableCell>
                  <TableCell className="text-center font-bold text-foreground">
                    <div className="space-y-0.5">
                      <div>{inc.dias_duracion} {inc.dias_duracion === 1 ? 'd' : 'd'}</div>
                      {inc.dias_descanso !== undefined && inc.dias_descanso > 0 && (
                        <div className="text-[10px] text-amber-400 font-normal">
                          +{inc.dias_descanso} desc.
                        </div>
                      )}
                    </div>
                  </TableCell>
                  <TableCell className="text-center">
                    {inc.numero_incapacidad_imss ? (
                      <span className="font-mono font-bold text-amber-400 bg-amber-500/10 px-2 py-0.5 rounded border border-amber-500/25">
                        {inc.numero_incapacidad_imss}
                      </span>
                    ) : (
                      <span className="text-muted-foreground/40 font-sans text-[11px]">N/A</span>
                    )}
                  </TableCell>
                  <TableCell className="text-center">
                    {inc.con_goce_sueldo ? (
                      <span className="text-[10px] font-semibold text-emerald-400 bg-emerald-500/10 px-1.5 py-0.5 rounded">
                        Sí (Pagado)
                      </span>
                    ) : (
                      <span className="text-[10px] font-semibold text-rose-400 bg-rose-500/10 px-1.5 py-0.5 rounded">
                        No (Descontado / IMSS)
                      </span>
                    )}
                  </TableCell>
                  <TableCell className="font-sans text-xs max-w-[220px]">
                    <div className="font-medium text-foreground truncate" title={inc.motivo}>
                      {inc.motivo}
                    </div>
                    {inc.diagnostico && (
                      <div className="text-[10px] text-muted-foreground truncate" title={inc.diagnostico}>
                        {inc.diagnostico}
                      </div>
                    )}
                  </TableCell>
                  <TableCell className="font-sans text-[11px] text-muted-foreground">
                    <div>{inc.registrado_por}</div>
                    <div className="text-[9px] opacity-70">
                      {new Date(inc.created_at).toLocaleDateString()}
                    </div>
                  </TableCell>
                  <TableCell className="text-right">
                    <Button
                      variant="ghost"
                      size="icon"
                      onClick={() => handleDelete(inc)}
                      className="h-7 w-7 text-rose-400 hover:text-rose-300 hover:bg-rose-500/10"
                      title="Eliminar incidencia y recalcular asistencias"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </Button>
                  </TableCell>
                </TableRow>
              ))
            )}
          </TableBody>
        </Table>
      </div>

      {/* Modal Registrar Incidencia Oficial */}
      {isCreateOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/70 backdrop-blur-sm animate-fade-in">
          <div className="relative w-full max-w-lg rounded-2xl border border-border/90 bg-card p-6 shadow-2xl space-y-4 max-h-[90vh] overflow-y-auto">
            <div className="flex items-center justify-between pb-3 border-b border-border/70">
              <div className="flex items-center gap-2">
                <FileText className="h-5 w-5 text-primary" />
                <h3 className="text-base font-bold text-foreground">
                  Registrar Incidencia de Asistencia
                </h3>
              </div>
              <button
                onClick={() => setIsCreateOpen(false)}
                className="text-muted-foreground hover:text-foreground text-sm font-bold"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            {formError && (
              <div className="p-3 rounded-lg border border-rose-500/30 bg-rose-500/10 text-rose-300 text-xs flex items-center gap-2">
                <AlertCircle className="h-4 w-4 flex-shrink-0" />
                <span>{formError}</span>
              </div>
            )}

            <form onSubmit={handleCreateIncident} className="space-y-4 text-xs">
              {/* Selector de Colaborador */}
              <div className="space-y-1.5">
                <label className="font-semibold text-foreground">
                  Colaborador <span className="text-rose-500">*</span>
                </label>
                <select
                  value={formUserId}
                  onChange={e => setFormUserId(e.target.value)}
                  required
                  className="w-full rounded-lg border border-border/80 bg-background px-3 py-2 text-xs text-foreground focus:border-primary focus:outline-none"
                >
                  <option value="">-- Seleccionar Colaborador --</option>
                  {users.map(u => {
                    const fullName = u.nombres
                      ? `${u.nombres} ${u.apellido_paterno || ''} ${u.apellido_materno || ''}`.trim()
                      : u.nombre_reloj || u.name;
                    return (
                      <option key={u.id} value={u.id}>
                        PIN {u.pin} - {fullName} {u.numero_trabajador ? `(#${u.numero_trabajador})` : ''}
                      </option>
                    );
                  })}
                </select>
              </div>

              {/* Selector de Tipo de Incidencia */}
              <div className="space-y-1.5">
                <label className="font-semibold text-foreground">
                  Tipo de Incidencia (Catálogo LFT / IMSS) <span className="text-rose-500">*</span>
                </label>
                <select
                  value={formTipo}
                  onChange={e => handleTipoChange(e.target.value)}
                  className="w-full rounded-lg border border-border/80 bg-background px-3 py-2 text-xs text-foreground font-semibold focus:border-primary focus:outline-none"
                >
                  {catalog.map(cat => (
                    <option key={cat.codigo} value={cat.codigo}>
                      {cat.nombre} {cat.es_incapacidad ? '(IMSS Folio Requerido)' : ''}
                    </option>
                  ))}
                </select>
                {selectedCatalogItem && (
                  <p className="text-[11px] text-muted-foreground italic">
                    {selectedCatalogItem.descripcion}
                  </p>
                )}
              </div>

              {/* Bloque especial obligatorio si es Incapacidad IMSS */}
              {formTipo.startsWith('incapacidad') && (
                <div className="p-3.5 rounded-xl border border-amber-500/30 bg-amber-500/10 space-y-3 animate-fade-in">
                  <div className="flex items-center gap-2 text-amber-300 font-semibold">
                    <Hospital className="h-4 w-4" />
                    <span>Requisitos Normativos del IMSS</span>
                  </div>

                  <div className="space-y-1">
                    <label className="font-semibold text-amber-200">
                      Número de Incapacidad del IMSS (Folio oficial) <span className="text-rose-400">*</span>
                    </label>
                    <input
                      type="text"
                      placeholder="Ej. RT-12345678 o EG-98765432"
                      value={formFolioImss}
                      onChange={e => setFormFolioImss(e.target.value)}
                      required
                      className="w-full rounded-lg border border-amber-500/40 bg-background px-3 py-2 font-mono text-xs font-bold text-amber-400 placeholder:text-muted-foreground focus:border-amber-400 focus:outline-none uppercase"
                    />
                    <span className="text-[10px] text-amber-300/80">
                      Folio alfanumérico impreso en la boleta de incapacidad emitida por el IMSS.
                    </span>
                  </div>

                  <div className="grid grid-cols-2 gap-2">
                    <div className="space-y-1">
                      <label className="text-[11px] font-semibold text-amber-200">Ramo del Seguro</label>
                      <select
                        value={formRamoSeguro}
                        onChange={e => setFormRamoSeguro(e.target.value)}
                        className="w-full rounded-lg border border-amber-500/40 bg-background px-2 py-1.5 text-xs text-foreground"
                      >
                        <option value="enfermedad_general">Enfermedad General (60% IMSS)</option>
                        <option value="riesgo_trabajo">Riesgo de Trabajo (100% IMSS)</option>
                        <option value="maternidad">Maternidad (100% IMSS)</option>
                      </select>
                    </div>

                    <div className="space-y-1">
                      <label className="text-[11px] font-semibold text-amber-200">Control Incapacidad</label>
                      <select
                        value={formControlIncapacidad}
                        onChange={e => setFormControlIncapacidad(e.target.value)}
                        className="w-full rounded-lg border border-amber-500/40 bg-background px-2 py-1.5 text-xs text-foreground"
                      >
                        <option value="inicial">Inicial</option>
                        <option value="subsecuente">Subsecuente</option>
                        <option value="alta">Alta médica</option>
                        <option value="prenatal">Prenatal</option>
                        <option value="postnatal">Postnatal</option>
                      </select>
                    </div>
                  </div>
                </div>
              )}

              {/* Rango de Fechas */}
              <div className="grid grid-cols-2 gap-3">
                <div className="space-y-1.5">
                  <label className="font-semibold text-foreground">Fecha Inicio</label>
                  <input
                    type="date"
                    value={formFechaInicio}
                    onChange={e => setFormFechaInicio(e.target.value)}
                    required
                    className="w-full rounded-lg border border-border/80 bg-background px-3 py-2 text-xs text-foreground focus:border-primary focus:outline-none"
                  />
                </div>

                <div className="space-y-1.5">
                  <label className="font-semibold text-foreground">Fecha Fin</label>
                  <input
                    type="date"
                    value={formFechaFin}
                    onChange={e => setFormFechaFin(e.target.value)}
                    required
                    className="w-full rounded-lg border border-border/80 bg-background px-3 py-2 text-xs text-foreground focus:border-primary focus:outline-none"
                  />
                </div>
              </div>

              {/* Cómputo inteligente de días según horario y descanso semanal */}
              <div className="p-3.5 rounded-xl border border-primary/30 bg-primary/5 space-y-2.5">
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-2">
                    <Calendar className="h-4 w-4 text-primary" />
                    <span className="font-bold text-foreground">
                      {isCalculatingDays ? (
                        <span className="text-muted-foreground flex items-center gap-1.5 font-normal">
                          <RefreshCw className="h-3 w-3 animate-spin text-primary" />
                          Consultando horario del trabajador...
                        </span>
                      ) : daysCalc ? (
                        <span>
                          Duración efectiva:{' '}
                          <span className="text-primary font-bold">
                            {daysCalc.dias_efectivos} {daysCalc.dias_efectivos === 1 ? 'día hábil' : 'días hábiles'}
                          </span>
                        </span>
                      ) : (
                        <span>
                          Duración: {formDiasDuracion} {formDiasDuracion === 1 ? 'día' : 'días'}
                        </span>
                      )}
                    </span>
                  </div>

                  <div className="flex items-center gap-2.5">
                    <span className="font-medium text-xs text-foreground">Con Goce de Sueldo</span>
                    <Switch
                      checked={formConGoce}
                      onCheckedChange={setFormConGoce}
                    />
                  </div>
                </div>

                {daysCalc && (
                  <div className="space-y-2 pt-1 border-t border-border/50">
                    <div className="flex flex-wrap items-center justify-between gap-2 text-[11px]">
                      <span className="text-muted-foreground">
                        Turno: <strong className="text-foreground">{daysCalc.turno_nombre}</strong>
                      </span>
                      <div className="flex items-center gap-3">
                        <span className="text-muted-foreground">
                          Naturales: <strong className="text-foreground">{daysCalc.dias_totales}d</strong>
                        </span>
                        <span className="text-amber-400 font-semibold">
                          Descansos exentos: {daysCalc.dias_descanso}d
                        </span>
                        {daysCalc.dias_festivos > 0 && (
                          <span className="text-indigo-400 font-semibold">
                            Festivos: {daysCalc.dias_festivos}d
                          </span>
                        )}
                      </div>
                    </div>

                    {formTipo === 'vacaciones' && daysCalc.saldo_vacaciones_disponible !== undefined && (
                      <div className="flex items-center justify-between p-2 rounded-lg bg-card/60 border border-border/60 text-[11px]">
                        <span className="text-muted-foreground">
                          Saldo disponible actual:{' '}
                          <strong className="text-foreground font-mono">
                            {daysCalc.saldo_vacaciones_disponible} d
                          </strong>
                        </span>
                        <span className="text-muted-foreground">
                          Saldo restante estimado:{' '}
                          <strong
                            className={
                              (daysCalc.saldo_restante_estimado ?? 0) < 0
                                ? 'text-rose-400 font-bold font-mono'
                                : 'text-emerald-400 font-bold font-mono'
                            }
                          >
                            {daysCalc.saldo_restante_estimado} d
                          </strong>
                        </span>
                      </div>
                    )}

                    {(daysCalc.saldo_restante_estimado ?? 0) < 0 && formTipo === 'vacaciones' && (
                      <div className="p-2 rounded border border-rose-500/40 bg-rose-500/10 text-rose-300 text-[11px] flex items-center gap-1.5">
                        <AlertTriangle className="h-3.5 w-3.5 text-rose-400 shrink-0" />
                        <span>
                          ¡Atención! La solicitud requiere {daysCalc.dias_efectivos} días hábiles pero el saldo disponible es de {daysCalc.saldo_vacaciones_disponible} días.
                        </span>
                      </div>
                    )}
                  </div>
                )}
              </div>

              {/* Motivo de justificación */}
              <div className="space-y-1.5">
                <label className="font-semibold text-foreground">
                  Motivo / Justificación <span className="text-rose-500">*</span>
                </label>
                <input
                  type="text"
                  placeholder="Ej. Accidente en trayecto, Permiso por paternidad, Vacaciones..."
                  value={formMotivo}
                  onChange={e => setFormMotivo(e.target.value)}
                  required
                  className="w-full rounded-lg border border-border/80 bg-background px-3 py-2 text-xs text-foreground focus:border-primary focus:outline-none"
                />
              </div>

              {/* Diagnóstico médico o notas */}
              <div className="space-y-1.5">
                <label className="font-semibold text-foreground">Diagnóstico Clínico / Observaciones (Opcional)</label>
                <textarea
                  placeholder="Diagnóstico médico CIE-10 o notas internas de auditoría..."
                  value={formDiagnostico}
                  onChange={e => setFormDiagnostico(e.target.value)}
                  rows={2}
                  className="w-full rounded-lg border border-border/80 bg-background px-3 py-2 text-xs text-foreground focus:border-primary focus:outline-none"
                />
              </div>

              {/* Acciones */}
              <div className="flex items-center justify-end space-x-2 pt-3 border-t border-border/70">
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  onClick={() => setIsCreateOpen(false)}
                >
                  Cancelar
                </Button>

                <Button
                  type="submit"
                  size="sm"
                  disabled={isSubmitting}
                  className="bg-primary hover:bg-primary/90 text-primary-foreground font-semibold flex items-center gap-1.5"
                >
                  {isSubmitting ? (
                    <>
                      <RefreshCw className="h-3.5 w-3.5 animate-spin" />
                      <span>Recalculando asistencias...</span>
                    </>
                  ) : (
                    <>
                      <CheckCircle2 className="h-3.5 w-3.5" />
                      <span>Guardar y Recalcular Asistencias</span>
                    </>
                  )}
                </Button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
};
