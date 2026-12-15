import React, { useState, useEffect } from 'react';
import { Calendar, Plus, Sparkles, Trash2, Edit2, CheckCircle, AlertTriangle, ShieldCheck, RefreshCw } from 'lucide-react';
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
import { Switch } from '@/components/ui/switch';
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription, DialogFooter } from '@/components/ui/dialog';
import { getHolidays, createHoliday, updateHoliday, deleteHoliday, seedMexicanHolidays } from '@/api/holidays';
import type { Holiday, HolidayType } from '@/types';
import { formatDate } from '@/lib/utils';

export const HolidayManager: React.FC = () => {
  const [holidays, setHolidays] = useState<Holiday[]>([]);
  const [loading, setLoading] = useState(false);
  const [selectedYear, setSelectedYear] = useState<number>(new Date().getFullYear());
  const [filterTipo, setFilterTipo] = useState<string>('todos');

  // Modal State
  const [isModalOpen, setIsModalOpen] = useState(false);
  const [editingHoliday, setEditingHoliday] = useState<Holiday | null>(null);
  const [nombre, setNombre] = useState('');
  const [fecha, setFecha] = useState('');
  const [tipo, setTipo] = useState<HolidayType>('empresa');
  const [conGoceSueldo, setConGoceSueldo] = useState(true);
  const [requiereChecada, setRequiereChecada] = useState(false);
  const [descripcion, setDescripcion] = useState('');
  const [isSubmitting, setIsSubmitting] = useState(false);

  const loadHolidays = async () => {
    setLoading(true);
    try {
      const data = await getHolidays(selectedYear, filterTipo === 'todos' ? undefined : filterTipo);
      setHolidays(data);
    } catch (err) {
      console.error('Error cargando días festivos:', err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadHolidays();
  }, [selectedYear, filterTipo]);

  const handleSeedYear = async () => {
    setLoading(true);
    try {
      await seedMexicanHolidays(selectedYear);
      await loadHolidays();
    } catch (err) {
      console.error('Error generando festivos LFT:', err);
    } finally {
      setLoading(false);
    }
  };

  const handleDelete = async (id: string, name: string) => {
    if (!confirm(`¿Eliminar el día inhábil "${name}"?`)) return;
    try {
      await deleteHoliday(id);
      await loadHolidays();
    } catch (err) {
      console.error('Error eliminando día festivo:', err);
    }
  };

  const handleOpenNew = () => {
    setEditingHoliday(null);
    setNombre('');
    setFecha('');
    setTipo('empresa');
    setConGoceSueldo(true);
    setRequiereChecada(false);
    setDescripcion('');
    setIsModalOpen(true);
  };

  const handleEdit = (h: Holiday) => {
    setEditingHoliday(h);
    setNombre(h.nombre);
    setFecha(h.fecha.substring(0, 10));
    setTipo(h.tipo);
    setConGoceSueldo(h.con_goce_sueldo);
    setRequiereChecada(h.requiere_checada);
    setDescripcion(h.descripcion || '');
    setIsModalOpen(true);
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!nombre.trim() || !fecha) return;

    setIsSubmitting(true);
    try {
      if (editingHoliday) {
        await updateHoliday(editingHoliday.id, {
          nombre: nombre.trim(),
          fecha,
          tipo,
          con_goce_sueldo: conGoceSueldo,
          requiere_checada: requiereChecada,
          descripcion: descripcion.trim() || null,
        });
      } else {
        await createHoliday({
          nombre: nombre.trim(),
          fecha,
          tipo,
          con_goce_sueldo: conGoceSueldo,
          requiere_checada: requiereChecada,
          descripcion: descripcion.trim() || null,
        });
      }
      setIsModalOpen(false);
      setEditingHoliday(null);
      setNombre('');
      setFecha('');
      setDescripcion('');
      await loadHolidays();
    } catch (err: any) {
      alert(err.message || (editingHoliday ? 'Error al actualizar día festivo.' : 'Error registrando día festivo o ya existe para esa fecha.'));
      console.error(err);
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <div className="space-y-4">
      {/* Policy banner */}
      <div className="rounded-xl border border-primary/20 bg-primary/5 p-4 space-y-2">
        <div className="flex items-center space-x-2 text-xs font-semibold text-foreground">
          <ShieldCheck className="h-4 w-4 text-primary" />
          <span>Reglas Laborales de Descanso Obligatorio y Días de Empresa (México)</span>
        </div>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-xs text-muted-foreground">
          <div className="rounded-lg bg-card/80 p-3 border border-border/60">
            <strong className="text-foreground block mb-1">Días Oficiales LFT (Art. 74 y 75 LFT)</strong>
            Descanso obligatorio con goce de salario íntegro. No requiere checada. Si el empleado labora en este día, tiene derecho a que se le pague su salario normal más un salario doble por el servicio prestado (pago triple total).
          </div>
          <div className="rounded-lg bg-card/80 p-3 border border-border/60">
            <strong className="text-foreground block mb-1">Días Extra de Empresa</strong>
            Días no laborables otorgados por la organización (ej. Jueves y Viernes Santo, Día de Muertos, Aniversario). La empresa define si son con goce de sueldo y si se requiere o no checada.
          </div>
        </div>
      </div>

      {/* Filter and Action Bar */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 bg-card p-3 rounded-xl border border-border/70">
        <div className="flex items-center space-x-2">
          <select
            value={selectedYear}
            onChange={e => setSelectedYear(Number(e.target.value))}
            className="h-8 px-2.5 rounded-lg border border-border bg-background text-xs font-semibold text-foreground"
          >
            {[2024, 2025, 2026, 2027, 2028].map(y => (
              <option key={y} value={y}>
                Año {y}
              </option>
            ))}
          </select>

          <select
            value={filterTipo}
            onChange={e => setFilterTipo(e.target.value)}
            className="h-8 px-2.5 rounded-lg border border-border bg-background text-xs text-foreground"
          >
            <option value="todos">Todos los Tipos</option>
            <option value="oficial_lft">Oficiales LFT</option>
            <option value="empresa">Días Empresa</option>
          </select>

          <Button
            variant="ghost"
            size="sm"
            onClick={loadHolidays}
            disabled={loading}
            className="h-8 text-xs"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
          </Button>
        </div>

        <div className="flex items-center space-x-2">
          <Button
            variant="outline"
            size="sm"
            onClick={handleSeedYear}
            disabled={loading}
            className="h-8 text-xs flex items-center gap-1.5"
          >
            <Sparkles className="h-3.5 w-3.5 text-amber-400" />
            Cargar Oficiales LFT ({selectedYear})
          </Button>

          <Button
            size="sm"
            onClick={handleOpenNew}
            className="h-8 text-xs flex items-center gap-1.5"
          >
            <Plus className="h-3.5 w-3.5" />
            Nuevo Día Inhábil
          </Button>
        </div>
      </div>

      {/* Holidays Table */}
      <div className="rounded-xl border border-border/80 bg-card overflow-hidden shadow-sm">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Fecha</TableHead>
              <TableHead>Nombre del Día</TableHead>
              <TableHead>Tipo de Día</TableHead>
              <TableHead>Goce de Sueldo</TableHead>
              <TableHead>Checada en Reloj</TableHead>
              <TableHead>Fundamento / Observaciones</TableHead>
              <TableHead className="text-right">Acción</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {holidays.length === 0 ? (
              <TableRow>
                <TableCell colSpan={7} className="h-28 text-center text-xs text-muted-foreground">
                  No hay días festivos configurados para este año. Haz clic en "Cargar Oficiales LFT" para autogenerarlos.
                </TableCell>
              </TableRow>
            ) : (
              holidays.map(h => (
                <TableRow key={h.id}>
                  <TableCell className="font-mono text-xs font-bold text-foreground">
                    {formatDate(h.fecha)}
                  </TableCell>

                  <TableCell className="font-semibold text-xs text-foreground">
                    {h.nombre}
                  </TableCell>

                  <TableCell>
                    {h.tipo === 'oficial_lft' ? (
                      <Badge variant="default" className="text-[10px] bg-blue-600/15 text-blue-400 border border-blue-500/30">
                        Oficial LFT Art. 74
                      </Badge>
                    ) : (
                      <Badge variant="outline" className="text-[10px] bg-purple-500/10 text-purple-400 border-purple-500/30">
                        Día Empresa
                      </Badge>
                    )}
                  </TableCell>

                  <TableCell className="text-xs">
                    {h.con_goce_sueldo ? (
                      <span className="flex items-center gap-1 text-emerald-400 text-[11px] font-medium">
                        <CheckCircle className="h-3.5 w-3.5" />
                        100% Pagado
                      </span>
                    ) : (
                      <span className="text-muted-foreground text-[11px]">Sin goce</span>
                    )}
                  </TableCell>

                  <TableCell className="text-xs">
                    {h.requiere_checada ? (
                      <Badge variant="warning" className="text-[10px]">
                        Requiere checar
                      </Badge>
                    ) : (
                      <span className="text-muted-foreground/70 text-[11px]">
                        No requerida (automático)
                      </span>
                    )}
                  </TableCell>

                  <TableCell className="text-xs text-muted-foreground max-w-[240px] truncate" title={h.descripcion || ''}>
                    {h.descripcion || '—'}
                  </TableCell>

                  <TableCell className="text-right">
                    <div className="flex items-center justify-end space-x-1">
                      <Button
                        variant="ghost"
                        size="sm"
                        onClick={() => handleEdit(h)}
                        className="h-7 w-7 p-0 text-muted-foreground hover:text-foreground hover:bg-muted"
                        title="Editar día inhábil / festivo"
                      >
                        <Edit2 className="h-3.5 w-3.5" />
                      </Button>
                      <Button
                        variant="ghost"
                        size="sm"
                        onClick={() => handleDelete(h.id, h.nombre)}
                        className="h-7 w-7 p-0 text-muted-foreground hover:text-rose-400 hover:bg-rose-500/10"
                        title="Eliminar día inhábil"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </Button>
                    </div>
                  </TableCell>
                </TableRow>
              ))
            )}
          </TableBody>
        </Table>
      </div>

      {/* Modal Crear / Editar Día */}
      <Dialog
        open={isModalOpen}
        onOpenChange={isOpen => {
          if (!isOpen) {
            setIsModalOpen(false);
            setEditingHoliday(null);
          }
        }}
      >
        <DialogContent className="max-w-md">
          <DialogHeader>
            <div className="flex items-center space-x-2">
              <Calendar className="h-5 w-5 text-primary" />
              <DialogTitle>
                {editingHoliday ? 'Editar Día Inhábil / Festivo' : 'Registrar Día Inhábil / Festivo'}
              </DialogTitle>
            </div>
            <DialogDescription>
              {editingHoliday
                ? 'Modifica las condiciones, reglas de pago o requerimiento de checada de este día inhábil.'
                : 'Agrega una fecha con reglas de descanso para su consideración automática en las tarjetas de asistencia.'}
            </DialogDescription>
          </DialogHeader>

          <form onSubmit={handleSubmit} className="space-y-3.5">
            <div>
              <label className="text-xs font-semibold text-muted-foreground uppercase tracking-wider mb-1 block">
                Nombre del Día *
              </label>
              <Input
                placeholder="Ej. Aniversario de la Empresa, Jueves Santo"
                value={nombre}
                onChange={e => setNombre(e.target.value)}
                required
              />
            </div>

            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="text-xs font-semibold text-muted-foreground uppercase tracking-wider mb-1 block">
                  Fecha *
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
                  Tipo de Día
                </label>
                <select
                  value={tipo}
                  onChange={e => setTipo(e.target.value as HolidayType)}
                  className="w-full h-9 px-3 rounded-md border border-input bg-background text-xs text-foreground focus:outline-none focus:ring-1 focus:ring-primary"
                >
                  <option value="empresa">Día Empresa</option>
                  <option value="oficial_lft">Oficial LFT</option>
                  <option value="otro">Otro</option>
                </select>
              </div>
            </div>

            <div className="rounded-lg border border-border p-3 space-y-3 bg-muted/20">
              <div className="flex items-center justify-between">
                <div className="space-y-0.5">
                  <span className="text-xs font-semibold text-foreground block">
                    Con Goce de Sueldo
                  </span>
                  <span className="text-[11px] text-muted-foreground block">
                    Se computa y paga como jornada normal trabajada.
                  </span>
                </div>
                <Switch
                  checked={conGoceSueldo}
                  onCheckedChange={setConGoceSueldo}
                />
              </div>

              <div className="flex items-center justify-between pt-2 border-t border-border/40">
                <div className="space-y-0.5">
                  <span className="text-xs font-semibold text-foreground block">
                    Requiere Checada Manual en el Reloj
                  </span>
                  <span className="text-[11px] text-muted-foreground block">
                    Exige asistencia física registrada en terminal biométrica.
                  </span>
                </div>
                <Switch
                  checked={requiereChecada}
                  onCheckedChange={setRequiereChecada}
                />
              </div>
            </div>

            <div>
              <label className="text-xs font-semibold text-muted-foreground uppercase tracking-wider mb-1 block">
                Descripción / Justificación
              </label>
              <Input
                placeholder="Ej. Otorgado por Dirección General"
                value={descripcion}
                onChange={e => setDescripcion(e.target.value)}
              />
            </div>

            <DialogFooter className="pt-2">
              <Button
                type="button"
                variant="ghost"
                size="sm"
                onClick={() => {
                  setIsModalOpen(false);
                  setEditingHoliday(null);
                }}
              >
                Cancelar
              </Button>
              <Button type="submit" size="sm" disabled={isSubmitting}>
                {isSubmitting
                  ? 'Guardando...'
                  : editingHoliday
                  ? 'Actualizar Día Inhábil'
                  : 'Guardar Día Inhábil'}
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
    </div>
  );
};
