import React, { useState, useEffect } from 'react';
import { Coffee, Utensils, Plus, CheckCircle, XCircle, Trash2, ShieldCheck, Clock, AlertCircle } from 'lucide-react';
import {
  Table,
  TableHeader,
  TableBody,
  TableHead,
  TableRow,
  TableCell,
} from '@/components/ui/table';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription, DialogFooter } from '@/components/ui/dialog';
import { getBreakOverrides, createBreakOverride, updateBreakOverrideStatus, deleteBreakOverride } from '@/api/breakOverrides';
import { getShifts } from '@/api/shifts';
import { getUsers } from '@/api/users';
import type { BreakScheduleOverride, Shift, BiometricUser } from '@/types';

export const BreakOverrideManager: React.FC = () => {
  const [overrides, setOverrides] = useState<BreakScheduleOverride[]>([]);
  const [shifts, setShifts] = useState<Shift[]>([]);
  const [users, setUsers] = useState<BiometricUser[]>([]);
  const [loading, setLoading] = useState(false);

  // Filters
  const [filterTipo, setFilterTipo] = useState<string>('todos');
  const [filterStatus, setFilterStatus] = useState<string>('todos');

  // Modal State
  const [isModalOpen, setIsModalOpen] = useState(false);
  const [scope, setScope] = useState<'user' | 'shift'>('user');
  const [selectedUserId, setSelectedUserId] = useState<string>('');
  const [selectedShiftId, setSelectedShiftId] = useState<string>('');
  const [fecha, setFecha] = useState(new Date().toISOString().substring(0, 10));
  const [tipo, setTipo] = useState<'descanso' | 'comida'>('descanso');
  const [horaInicio, setHoraInicio] = useState('11:30');
  const [horaFin, setHoraFin] = useState('11:40');
  const [minutos, setMinutos] = useState(10);
  const [motivo, setMotivo] = useState('');
  const [isSubmitting, setIsSubmitting] = useState(false);

  const loadData = async () => {
    setLoading(true);
    try {
      const [overridesData, shiftsData, usersData] = await Promise.all([
        getBreakOverrides({
          tipo: filterTipo === 'todos' ? undefined : filterTipo,
          status: filterStatus === 'todos' ? undefined : filterStatus,
        }),
        getShifts(),
        getUsers(),
      ]);
      setOverrides(overridesData);
      setShifts(shiftsData);
      setUsers(usersData.items);
      if (shiftsData.length > 0 && !selectedShiftId) {
        setSelectedShiftId(shiftsData[0].id);
      }
      if (usersData.items.length > 0 && !selectedUserId) {
        setSelectedUserId(usersData.items[0].id);
      }
    } catch (err) {
      console.error('Error cargando excepciones de horario:', err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, [filterTipo, filterStatus]);

  const handleOpenNew = (defaultTipo: 'descanso' | 'comida' = 'descanso') => {
    setTipo(defaultTipo);
    if (defaultTipo === 'descanso') {
      setHoraInicio('11:30');
      setHoraFin('11:40');
      setMinutos(10);
    } else {
      setHoraInicio('14:00');
      setHoraFin('15:00');
      setMinutos(60);
    }
    setMotivo('');
    setFecha(new Date().toISOString().substring(0, 10));
    setIsModalOpen(true);
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!motivo.trim()) {
      alert('Por favor especifique la causa o motivo extraordinario.');
      return;
    }

    setIsSubmitting(true);
    try {
      await createBreakOverride({
        biometric_user_id: scope === 'user' ? selectedUserId : null,
        shift_id: scope === 'shift' ? selectedShiftId : null,
        fecha,
        tipo,
        hora_inicio_autorizada: `${horaInicio}:00`,
        hora_fin_autorizada: `${horaFin}:00`,
        minutos_autorizados: Number(minutos) || (tipo === 'descanso' ? 10 : 60),
        motivo: motivo.trim(),
        status: 'aprobado',
      });
      setIsModalOpen(false);
      await loadData();
    } catch (err: any) {
      alert(err.message || 'Error registrando autorización');
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleStatusChange = async (id: string, newStatus: 'aprobado' | 'rechazado') => {
    try {
      await updateBreakOverrideStatus(id, newStatus);
      await loadData();
    } catch (err: any) {
      alert(err.message || 'Error actualizando estado');
    }
  };

  const handleDelete = async (id: string) => {
    if (!confirm('¿Eliminar esta autorización de cambio de horario?')) return;
    try {
      await deleteBreakOverride(id);
      await loadData();
    } catch (err: any) {
      alert(err.message || 'Error al eliminar');
    }
  };

  return (
    <div className="space-y-4">
      {/* Policy banner */}
      <div className="rounded-xl border border-border/80 bg-muted/20 p-4 space-y-2">
        <div className="flex items-center justify-between">
          <div className="flex items-center space-x-2 text-xs font-semibold text-foreground">
            <ShieldCheck className="h-4 w-4 text-emerald-400" />
            <span>Control de Contingencias Operativas — Comida y descanso</span>
          </div>
          <div className="flex items-center gap-2">
            <Button
              size="sm"
              variant="outline"
              onClick={() => handleOpenNew('descanso')}
              className="h-8 text-xs flex items-center gap-1.5 border-amber-500/30 text-amber-400 hover:bg-amber-500/10"
            >
              <Coffee className="h-3.5 w-3.5" />
              Mover descanso
            </Button>
            <Button
              size="sm"
              onClick={() => handleOpenNew('comida')}
              className="h-8 text-xs flex items-center gap-1.5"
            >
              <Utensils className="h-3.5 w-3.5" />
              Mover Comida
            </Button>
          </div>
        </div>
        <p className="text-xs text-muted-foreground leading-relaxed">
          Permite a Supervisores y Administradores autorizar de forma trazable el desplazamiento de descansos breves o comida cuando ocurren causas extraordinarias (mantenimientos, retrasos o urgencias de producción), evitando falsos retardos o incidencias en la pre-nómina.
        </p>
      </div>

      {/* Filter Bar */}
      <div className="flex flex-wrap items-center justify-between gap-3 bg-card p-3 rounded-xl border border-border">
        <div className="flex items-center gap-2 text-xs">
          <span className="text-muted-foreground">Tipo:</span>
          {(['todos', 'descanso', 'comida'] as const).map(t => (
            <button
              key={t}
              onClick={() => setFilterTipo(t)}
              className={`px-2.5 py-1 rounded-md text-xs font-medium capitalize transition-colors ${
                filterTipo === t
                  ? 'bg-primary text-primary-foreground'
                  : 'bg-muted/50 text-muted-foreground hover:bg-muted'
              }`}
            >
              {t}
            </button>
          ))}
        </div>

        <div className="flex items-center gap-2 text-xs">
          <span className="text-muted-foreground">Estado:</span>
          {(['todos', 'aprobado', 'pendiente', 'rechazado'] as const).map(s => (
            <button
              key={s}
              onClick={() => setFilterStatus(s)}
              className={`px-2.5 py-1 rounded-md text-xs font-medium capitalize transition-colors ${
                filterStatus === s
                  ? 'bg-primary text-primary-foreground'
                  : 'bg-muted/50 text-muted-foreground hover:bg-muted'
              }`}
            >
              {s}
            </button>
          ))}
        </div>
      </div>

      {/* Table */}
      <div className="rounded-xl border border-border/80 bg-card overflow-hidden shadow-sm">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Fecha</TableHead>
              <TableHead>Colaborador / Turno</TableHead>
              <TableHead>Tipo</TableHead>
              <TableHead>Horario Autorizado</TableHead>
              <TableHead>Causa Extraordinaria</TableHead>
              <TableHead>Autorizado Por</TableHead>
              <TableHead>Estado</TableHead>
              <TableHead className="text-right">Acciones</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {loading ? (
              <TableRow>
                <TableCell colSpan={8} className="text-center py-8 text-muted-foreground">
                  Cargando autorizaciones...
                </TableCell>
              </TableRow>
            ) : overrides.length === 0 ? (
              <TableRow>
                <TableCell colSpan={8} className="text-center py-8 text-muted-foreground text-xs">
                  No hay autorizaciones de cambio registradas.
                </TableCell>
              </TableRow>
            ) : (
              overrides.map(item => (
                <TableRow key={item.id}>
                  <TableCell className="font-mono text-xs font-bold text-foreground">
                    {item.fecha}
                  </TableCell>

                  <TableCell className="text-xs">
                    {item.employee_name ? (
                      <div>
                        <span className="font-semibold text-foreground">{item.employee_name}</span>
                        {item.employee_pin && (
                          <span className="text-[10px] text-muted-foreground block font-mono">
                            PIN: {item.employee_pin}
                          </span>
                        )}
                      </div>
                    ) : item.shift_name ? (
                      <Badge variant="outline" className="text-[10px] bg-primary/5 text-primary">
                        Turno: {item.shift_name} (Cuadrilla)
                      </Badge>
                    ) : (
                      <span className="text-muted-foreground text-[11px]">General</span>
                    )}
                  </TableCell>

                  <TableCell>
                    {item.tipo === 'descanso' ? (
                      <Badge variant="outline" className="text-[10px] border-amber-500/30 text-amber-400 bg-amber-500/10 flex items-center gap-1 w-fit">
                        <Coffee className="h-3 w-3" />
                        Descanso
                      </Badge>
                    ) : (
                      <Badge variant="outline" className="text-[10px] border-blue-500/30 text-blue-400 bg-blue-500/10 flex items-center gap-1 w-fit">
                        <Utensils className="h-3 w-3" />
                        Comida
                      </Badge>
                    )}
                  </TableCell>

                  <TableCell className="font-mono text-xs">
                    <span className="font-bold text-foreground flex items-center gap-1">
                      <Clock className="h-3 w-3 text-primary" />
                      {item.hora_inicio_autorizada?.substring(0, 5)} - {item.hora_fin_autorizada?.substring(0, 5)}
                    </span>
                    <span className="text-[10px] text-muted-foreground">
                      ({item.minutos_autorizados || (item.tipo === 'descanso' ? 10 : 60)} min)
                    </span>
                  </TableCell>

                  <TableCell className="text-xs text-muted-foreground max-w-xs truncate" title={item.motivo}>
                    {item.motivo}
                  </TableCell>

                  <TableCell className="text-xs">
                    <span className="font-medium text-foreground block">{item.autorizado_por}</span>
                    <span className="text-[10px] text-muted-foreground uppercase tracking-wider font-mono">
                      {item.rol_autorizador}
                    </span>
                  </TableCell>

                  <TableCell>
                    {item.status === 'aprobado' ? (
                      <Badge variant="success" className="text-[10px]">
                        Aprobado
                      </Badge>
                    ) : item.status === 'rechazado' ? (
                      <Badge variant="destructive" className="text-[10px]">
                        Rechazado
                      </Badge>
                    ) : (
                      <Badge variant="outline" className="text-[10px] text-amber-400 border-amber-500/30">
                        Pendiente
                      </Badge>
                    )}
                  </TableCell>

                  <TableCell className="text-right space-x-1">
                    {item.status !== 'aprobado' && (
                      <Button
                        size="sm"
                        variant="ghost"
                        onClick={() => handleStatusChange(item.id, 'aprobado')}
                        title="Aprobar"
                        className="h-7 w-7 p-0 text-emerald-400 hover:text-emerald-300"
                      >
                        <CheckCircle className="h-3.5 w-3.5" />
                      </Button>
                    )}
                    {item.status !== 'rechazado' && (
                      <Button
                        size="sm"
                        variant="ghost"
                        onClick={() => handleStatusChange(item.id, 'rechazado')}
                        title="Rechazar"
                        className="h-7 w-7 p-0 text-amber-400 hover:text-amber-300"
                      >
                        <XCircle className="h-3.5 w-3.5" />
                      </Button>
                    )}
                    <Button
                      size="sm"
                      variant="ghost"
                      onClick={() => handleDelete(item.id)}
                      title="Eliminar"
                      className="h-7 w-7 p-0 text-destructive hover:text-destructive/80"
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

      {/* Modal Nueva Autorización Extraordinaria */}
      <Dialog open={isModalOpen} onOpenChange={setIsModalOpen}>
        <DialogContent className="max-w-md">
          <DialogHeader>
            <DialogTitle className="flex items-center gap-2">
              <ShieldCheck className="h-5 w-5 text-primary" />
              Autorizar Desplazamiento de Horario
            </DialogTitle>
            <DialogDescription className="text-xs">
              Registra una excepción justificada para el horario de descanso o comida por causas extraordinarias.
            </DialogDescription>
          </DialogHeader>

          <form onSubmit={handleSubmit} className="space-y-4 py-2">
            {/* Alcance: Colaborador vs Turno */}
            <div className="space-y-1.5">
              <label className="text-xs font-semibold text-muted-foreground uppercase tracking-wider block">
                Alcance de la Autorización
              </label>
              <div className="grid grid-cols-2 gap-2">
                <button
                  type="button"
                  onClick={() => setScope('user')}
                  className={`p-2 rounded-lg border text-xs font-medium text-left transition-colors ${
                    scope === 'user'
                      ? 'border-primary bg-primary/10 text-foreground'
                      : 'border-border text-muted-foreground hover:bg-muted/30'
                  }`}
                >
                  Colaborador Individual
                </button>
                <button
                  type="button"
                  onClick={() => setScope('shift')}
                  className={`p-2 rounded-lg border text-xs font-medium text-left transition-colors ${
                    scope === 'shift'
                      ? 'border-primary bg-primary/10 text-foreground'
                      : 'border-border text-muted-foreground hover:bg-muted/30'
                  }`}
                >
                  Turno Completo (Cuadrilla)
                </button>
              </div>
            </div>

            {scope === 'user' ? (
              <div>
                <label className="text-xs font-semibold text-muted-foreground uppercase tracking-wider mb-1 block">
                  Colaborador
                </label>
                <select
                  value={selectedUserId}
                  onChange={e => setSelectedUserId(e.target.value)}
                  className="w-full h-9 rounded-md border border-input bg-background px-3 py-1 text-xs text-foreground focus:outline-none focus:ring-1 focus:ring-primary"
                  required
                >
                  {users.map(u => (
                    <option key={u.id} value={u.id}>
                      {u.nombres ? `${u.nombres} ${u.apellido_paterno || ''}` : u.nombre_reloj || u.name} (PIN: {u.pin})
                    </option>
                  ))}
                </select>
              </div>
            ) : (
              <div>
                <label className="text-xs font-semibold text-muted-foreground uppercase tracking-wider mb-1 block">
                  Plantilla de Turno Afectada
                </label>
                <select
                  value={selectedShiftId}
                  onChange={e => setSelectedShiftId(e.target.value)}
                  className="w-full h-9 rounded-md border border-input bg-background px-3 py-1 text-xs text-foreground focus:outline-none focus:ring-1 focus:ring-primary"
                  required
                >
                  {shifts.map(s => (
                    <option key={s.id} value={s.id}>
                      {s.nombre} ({s.hora_entrada.substring(0, 5)} - {s.hora_salida.substring(0, 5)})
                    </option>
                  ))}
                </select>
              </div>
            )}

            {/* Fecha y Tipo */}
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="text-xs font-semibold text-muted-foreground uppercase tracking-wider mb-1 block">
                  Fecha
                </label>
                <Input
                  type="date"
                  value={fecha}
                  onChange={e => setFecha(e.target.value)}
                  required
                />
              </div>

              <div>
                <label className="text-xs font-semibold text-muted-foreground uppercase tracking-wider mb-1 block">
                  Tipo de Horario
                </label>
                <select
                  value={tipo}
                  onChange={e => {
                    const nextTipo = e.target.value as 'descanso' | 'comida';
                    setTipo(nextTipo);
                    if (nextTipo === 'descanso') {
                      setHoraInicio('11:30');
                      setHoraFin('11:40');
                      setMinutos(10);
                    } else {
                      setHoraInicio('14:00');
                      setHoraFin('15:00');
                      setMinutos(60);
                    }
                  }}
                  className="w-full h-9 rounded-md border border-input bg-background px-3 py-1 text-xs text-foreground focus:outline-none focus:ring-1 focus:ring-primary"
                >
                  <option value="descanso">Descanso (10 min)</option>
                  <option value="comida">Comida Formal (60 min)</option>
                </select>
              </div>
            </div>

            {/* Horas Autorizadas */}
            <div className="grid grid-cols-3 gap-3">
              <div>
                <label className="text-[11px] text-muted-foreground mb-1 block">
                  Nueva Hora Inicio
                </label>
                <Input
                  type="time"
                  value={horaInicio}
                  onChange={e => setHoraInicio(e.target.value)}
                  required
                />
              </div>
              <div>
                <label className="text-[11px] text-muted-foreground mb-1 block">
                  Nueva Hora Fin
                </label>
                <Input
                  type="time"
                  value={horaFin}
                  onChange={e => setHoraFin(e.target.value)}
                  required
                />
              </div>
              <div>
                <label className="text-[11px] text-muted-foreground mb-1 block">
                  Minutos
                </label>
                <Input
                  type="number"
                  min="1"
                  max="180"
                  value={minutos}
                  onChange={e => setMinutos(Number(e.target.value))}
                  required
                />
              </div>
            </div>

            {/* Motivo Justificado */}
            <div>
              <label className="text-xs font-semibold text-muted-foreground uppercase tracking-wider mb-1 block">
                Causa Extraordinaria (Motivo de Auditoría) *
              </label>
              <textarea
                value={motivo}
                onChange={e => setMotivo(e.target.value)}
                placeholder="Ej. Paro técnico en línea de producción, retraso en entrega de insumos, reunión directiva imprevista..."
                rows={3}
                required
                className="w-full rounded-md border border-input bg-background p-2.5 text-xs text-foreground focus:outline-none focus:ring-1 focus:ring-primary placeholder:text-muted-foreground/60"
              />
            </div>

            <DialogFooter className="pt-2">
              <Button type="button" variant="outline" onClick={() => setIsModalOpen(false)}>
                Cancelar
              </Button>
              <Button type="submit" disabled={isSubmitting}>
                {isSubmitting ? 'Guardando...' : 'Aprobar y Autorizar'}
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
    </div>
  );
};
