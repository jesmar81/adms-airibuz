import React, { useState, useEffect } from 'react';
import { CalendarClock, Utensils, LogOut, Coffee, Plus, Trash2, Sparkles } from 'lucide-react';
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription, DialogFooter } from '@/components/ui/dialog';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { createShift, updateShift } from '@/api/shifts';
import type { Shift, ShiftBreakRule } from '@/types';

interface ShiftFormModalProps {
  open: boolean;
  onClose: () => void;
  onSuccess?: (savedShift: Shift) => void;
  shiftToEdit?: Shift | null;
}

const DAYS = [
  { id: 1, label: 'Lun' },
  { id: 2, label: 'Mar' },
  { id: 3, label: 'Mié' },
  { id: 4, label: 'Jue' },
  { id: 5, label: 'Vie' },
  { id: 6, label: 'Sáb' },
  { id: 7, label: 'Dom' },
];

export const ShiftFormModal: React.FC<ShiftFormModalProps> = ({
  open,
  onClose,
  onSuccess,
  shiftToEdit,
}) => {
  const [nombre, setNombre] = useState('');
  const [horaEntrada, setHoraEntrada] = useState('08:00');
  const [horaSalida, setHoraSalida] = useState('17:00');
  const [tolerancia, setTolerancia] = useState(10);
  const [retardoMayor, setRetardoMayor] = useState(30);
  const [diasLaborales, setDiasLaborales] = useState<number[]>([1, 2, 3, 4, 5]);

  // Horario de comida y salida automática
  const [horaInicioComida, setHoraInicioComida] = useState('13:00');
  const [horaFinComida, setHoraFinComida] = useState('14:00');
  const [minutosComida, setMinutosComida] = useState(60);
  const [comidaDescontable, setComidaDescontable] = useState(true);
  const [salidaAutomatica, setSalidaAutomatica] = useState(false);

  // Horario de descanso / picnic breve (ej. 11:00 a 11:10)
  const [horaInicioPicnic, setHoraInicioPicnic] = useState('11:00');
  const [horaFinPicnic, setHoraFinPicnic] = useState('11:10');
  const [minutosPicnic, setMinutosPicnic] = useState(10);
  const [picnicDescontable, setPicnicDescontable] = useState(false);

  // Pausas y descansos adicionales configurables dinámicamente
  const [pausasAdicionales, setPausasAdicionales] = useState<ShiftBreakRule[]>([]);

  const [isSubmitting, setIsSubmitting] = useState(false);

  useEffect(() => {
    if (shiftToEdit) {
      setNombre(shiftToEdit.nombre);
      setHoraEntrada(shiftToEdit.hora_entrada.substring(0, 5));
      setHoraSalida(shiftToEdit.hora_salida.substring(0, 5));
      setTolerancia(shiftToEdit.tolerancia_minutos);
      setRetardoMayor(shiftToEdit.retardo_mayor_minutos);
      setDiasLaborales(shiftToEdit.dias_laborales || [1, 2, 3, 4, 5]);
      setHoraInicioComida(shiftToEdit.hora_inicio_comida ? shiftToEdit.hora_inicio_comida.substring(0, 5) : '13:00');
      setHoraFinComida(shiftToEdit.hora_fin_comida ? shiftToEdit.hora_fin_comida.substring(0, 5) : '14:00');
      setMinutosComida(shiftToEdit.minutos_comida ?? 60);
      setComidaDescontable(shiftToEdit.comida_descontable ?? true);
      setSalidaAutomatica(Boolean(shiftToEdit.salida_automatica));
      setHoraInicioPicnic(shiftToEdit.hora_inicio_picnic ? shiftToEdit.hora_inicio_picnic.substring(0, 5) : '11:00');
      setHoraFinPicnic(shiftToEdit.hora_fin_picnic ? shiftToEdit.hora_fin_picnic.substring(0, 5) : '11:10');
      setMinutosPicnic(shiftToEdit.minutos_picnic ?? 10);
      setPicnicDescontable(Boolean(shiftToEdit.picnic_descontable));
      setPausasAdicionales(shiftToEdit.pausas_adicionales ? [...shiftToEdit.pausas_adicionales] : []);
    } else {
      setNombre('');
      setHoraEntrada('08:00');
      setHoraSalida('17:00');
      setTolerancia(10);
      setRetardoMayor(30);
      setDiasLaborales([1, 2, 3, 4, 5]);
      setHoraInicioComida('13:00');
      setHoraFinComida('14:00');
      setMinutosComida(60);
      setComidaDescontable(true);
      setSalidaAutomatica(false);
      setHoraInicioPicnic('11:00');
      setHoraFinPicnic('11:10');
      setMinutosPicnic(10);
      setPicnicDescontable(false);
      setPausasAdicionales([]);
    }
  }, [shiftToEdit, open]);

  const toggleDay = (dayId: number) => {
    setDiasLaborales(prev =>
      prev.includes(dayId) ? prev.filter(d => d !== dayId) : [...prev, dayId].sort()
    );
  };

  const handleAddPausa = () => {
    const newPausa: ShiftBreakRule = {
      id: `pausa-${Date.now()}`,
      nombre: `Pausa Activa ${pausasAdicionales.length + 1}`,
      tipo: 'pausa_activa',
      hora_inicio: '16:00',
      hora_fin: '16:15',
      minutos: 15,
      tolerancia_minutos: 3,
      es_descontable: false,
      es_obligatoria: true,
      requiere_checada: false,
      dias_aplicables: [1, 2, 3, 4, 5],
    };
    setPausasAdicionales(prev => [...prev, newPausa]);
  };

  const handleUpdatePausa = (index: number, field: keyof ShiftBreakRule, value: any) => {
    setPausasAdicionales(prev => {
      const copy = [...prev];
      copy[index] = { ...copy[index], [field]: value };
      if (field === 'hora_inicio' || field === 'hora_fin') {
        const ini = field === 'hora_inicio' ? value : copy[index].hora_inicio;
        const fin = field === 'hora_fin' ? value : copy[index].hora_fin;
        if (ini && fin) {
          const [h1, m1] = ini.split(':').map(Number);
          const [h2, m2] = fin.split(':').map(Number);
          const diff = (h2 * 60 + m2) - (h1 * 60 + m1);
          if (diff > 0) {
            copy[index].minutos = diff;
          }
        }
      }
      return copy;
    });
  };

  const handleRemovePausa = (index: number) => {
    setPausasAdicionales(prev => prev.filter((_, i) => i !== index));
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!nombre.trim()) return;

    setIsSubmitting(true);
    try {
      const payload = {
        nombre: nombre.trim(),
        hora_entrada: `${horaEntrada}:00`,
        hora_salida: `${horaSalida}:00`,
        tolerancia_minutos: Number(tolerancia),
        retardo_mayor_minutos: Number(retardoMayor),
        dias_laborales: diasLaborales,
        is_active: true,
        hora_inicio_comida: horaInicioComida ? `${horaInicioComida}:00` : null,
        hora_fin_comida: horaFinComida ? `${horaFinComida}:00` : null,
        minutos_comida: Number(minutosComida) || 60,
        comida_descontable: comidaDescontable,
        salida_automatica: salidaAutomatica,
        hora_inicio_picnic: horaInicioPicnic ? `${horaInicioPicnic}:00` : null,
        hora_fin_picnic: horaFinPicnic ? `${horaFinPicnic}:00` : null,
        minutos_picnic: Number(minutosPicnic) || 10,
        picnic_descontable: picnicDescontable,
        pausas_adicionales: pausasAdicionales,
      };

      let result: Shift;
      if (shiftToEdit) {
        result = await updateShift(shiftToEdit.id, payload);
      } else {
        result = await createShift(payload);
      }

      onSuccess?.(result);
      onClose();
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <Dialog open={open} onOpenChange={isOpen => !isOpen && onClose()}>
      <DialogContent className="max-w-lg max-h-[90vh] overflow-y-auto">
        <DialogHeader>
          <div className="flex items-center space-x-2">
            <CalendarClock className="h-5 w-5 text-primary" />
            <DialogTitle>{shiftToEdit ? 'Editar Turno Laboral' : 'Nuevo Turno Laboral'}</DialogTitle>
          </div>
          <DialogDescription>
            Configura horario general, horario de comida, márgenes de tolerancia y salida automática.
          </DialogDescription>
        </DialogHeader>

        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label className="text-xs font-semibold text-muted-foreground uppercase tracking-wider mb-1 block">
              Nombre del Turno *
            </label>
            <Input
              placeholder="Ej. Turno Matutino Planta"
              value={nombre}
              onChange={e => setNombre(e.target.value)}
              required
            />
          </div>

          {/* Horario Principal */}
          <div className="rounded-lg border border-border/70 p-3 bg-muted/10 space-y-3">
            <span className="text-xs font-bold text-foreground flex items-center gap-1.5">
              <CalendarClock className="h-3.5 w-3.5 text-primary" />
              Jornada de Trabajo
            </span>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="text-xs text-muted-foreground mb-1 block">
                  Hora de Entrada *
                </label>
                <Input
                  type="time"
                  value={horaEntrada}
                  onChange={e => setHoraEntrada(e.target.value)}
                  required
                />
              </div>
              <div>
                <label className="text-xs text-muted-foreground mb-1 block">
                  Hora de Salida *
                </label>
                <Input
                  type="time"
                  value={horaSalida}
                  onChange={e => setHoraSalida(e.target.value)}
                  required
                />
              </div>
            </div>
          </div>

          {/* Horario de Comida */}
          <div className="rounded-lg border border-border/70 p-3 bg-muted/10 space-y-3">
            <div className="flex items-center justify-between">
              <span className="text-xs font-bold text-foreground flex items-center gap-1.5">
                <Utensils className="h-3.5 w-3.5 text-amber-400" />
                Horario de Comida / Descanso (LFT Art. 63)
              </span>
              <span className="text-[11px] text-muted-foreground font-mono">
                {minutosComida} min
              </span>
            </div>
            <div className="grid grid-cols-3 gap-2.5">
              <div>
                <label className="text-[11px] text-muted-foreground mb-1 block">
                  Salida a Comer
                </label>
                <Input
                  type="time"
                  value={horaInicioComida}
                  onChange={e => setHoraInicioComida(e.target.value)}
                />
              </div>
              <div>
                <label className="text-[11px] text-muted-foreground mb-1 block">
                  Regreso de Comer
                </label>
                <Input
                  type="time"
                  value={horaFinComida}
                  onChange={e => setHoraFinComida(e.target.value)}
                />
              </div>
              <div>
                <label className="text-[11px] text-muted-foreground mb-1 block">
                  Minutos Comida
                </label>
                <Input
                  type="number"
                  min="0"
                  max="180"
                  value={minutosComida}
                  onChange={e => setMinutosComida(Number(e.target.value))}
                />
              </div>
            </div>

            <label className="flex items-center gap-2 pt-1 cursor-pointer">
              <input
                type="checkbox"
                checked={comidaDescontable}
                onChange={e => setComidaDescontable(e.target.checked)}
                className="rounded border-border text-primary focus:ring-primary/30"
              />
              <span className="text-xs text-foreground font-medium">
                Descontar tiempo de comida de la jornada laboral
              </span>
            </label>
          </div>

          {/* Horario de Descanso / Picnic */}
          <div className="rounded-lg border border-border/60 p-3.5 bg-muted/20 space-y-3">
            <div className="flex items-center justify-between">
              <span className="text-xs font-semibold text-foreground flex items-center gap-1.5">
                <Coffee className="h-4 w-4 text-amber-500" />
                Horario de Descanso / Picnic (Pausa Breve)
              </span>
              <span className="text-[10px] text-muted-foreground bg-muted px-2 py-0.5 rounded">
                Editable (Ej. 11:00 a 11:10)
              </span>
            </div>

            <div className="grid grid-cols-3 gap-3">
              <div>
                <label className="text-[11px] text-muted-foreground mb-1 block">
                  Inicio Picnic
                </label>
                <Input
                  type="time"
                  value={horaInicioPicnic}
                  onChange={e => setHoraInicioPicnic(e.target.value)}
                />
              </div>
              <div>
                <label className="text-[11px] text-muted-foreground mb-1 block">
                  Fin Picnic
                </label>
                <Input
                  type="time"
                  value={horaFinPicnic}
                  onChange={e => setHoraFinPicnic(e.target.value)}
                />
              </div>
              <div>
                <label className="text-[11px] text-muted-foreground mb-1 block">
                  Minutos Picnic
                </label>
                <Input
                  type="number"
                  min="0"
                  max="60"
                  value={minutosPicnic}
                  onChange={e => setMinutosPicnic(Number(e.target.value))}
                />
              </div>
            </div>

            <label className="flex items-center gap-2 pt-1 cursor-pointer">
              <input
                type="checkbox"
                checked={picnicDescontable}
                onChange={e => setPicnicDescontable(e.target.checked)}
                className="h-3.5 w-3.5 rounded border-border text-primary focus:ring-primary"
              />
              <span className="text-[11px] text-muted-foreground">
                Descontar de la jornada neta (Por defecto apagado: pausas breves de 10 min son tiempo pagado).
              </span>
            </label>
          </div>

          {/* Sección Dinámica: Otras Pausas y Descansos Adicionales */}
          <div className="rounded-lg border border-border/70 p-3.5 bg-muted/10 space-y-3">
            <div className="flex items-center justify-between">
              <div>
                <span className="text-xs font-bold text-foreground flex items-center gap-1.5">
                  <Sparkles className="h-4 w-4 text-primary" />
                  Pausas y Descansos Adicionales ({pausasAdicionales.length})
                </span>
                <p className="text-[11px] text-muted-foreground mt-0.5">
                  Configura pausas activas, lactancia, café o descansos con sus reglas específicas.
                </p>
              </div>

              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={handleAddPausa}
                className="h-7 text-xs border-primary/40 text-primary hover:bg-primary/10 flex items-center gap-1 font-medium"
              >
                <Plus className="h-3 w-3" />
                <span>Agregar Pausa</span>
              </Button>
            </div>

            {pausasAdicionales.length === 0 ? (
              <div className="rounded-md border border-dashed border-border/80 p-3 text-center text-xs text-muted-foreground">
                No hay pausas adicionales configuradas. Haz clic en "+ Agregar Pausa" si necesitas programar pausas activas, descansos de café o lactancia.
              </div>
            ) : (
              <div className="space-y-3">
                {pausasAdicionales.map((p, idx) => (
                  <div key={p.id || idx} className="rounded-lg border border-border/80 bg-card p-3 space-y-2.5 shadow-sm">
                    <div className="flex items-center justify-between gap-2 border-b border-border/60 pb-2">
                      <input
                        type="text"
                        placeholder="Nombre de la pausa..."
                        value={p.nombre}
                        onChange={e => handleUpdatePausa(idx, 'nombre', e.target.value)}
                        className="text-xs font-bold bg-transparent border-b border-transparent hover:border-border focus:border-primary focus:outline-none text-foreground flex-1"
                      />
                      <div className="flex items-center gap-2">
                        <select
                          value={p.tipo}
                          onChange={e => handleUpdatePausa(idx, 'tipo', e.target.value)}
                          className="text-[11px] rounded bg-muted px-1.5 py-0.5 text-muted-foreground border border-border/70 focus:outline-none"
                        >
                          <option value="pausa_activa">Pausa Activa</option>
                          <option value="descanso">Descanso 10-15m</option>
                          <option value="cafe">Pausa Café</option>
                          <option value="lactancia">Lactancia (Art. 170 LFT)</option>
                          <option value="picnic_vespertino">Picnic Vespertino</option>
                          <option value="personalizada">Personalizada</option>
                        </select>
                        <button
                          type="button"
                          onClick={() => handleRemovePausa(idx)}
                          className="text-muted-foreground hover:text-rose-400 p-0.5"
                          title="Eliminar esta pausa"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      </div>
                    </div>

                    <div className="grid grid-cols-3 gap-2">
                      <div>
                        <label className="text-[10px] text-muted-foreground mb-1 block">Inicio</label>
                        <Input
                          type="time"
                          value={p.hora_inicio || ''}
                          onChange={e => handleUpdatePausa(idx, 'hora_inicio', e.target.value)}
                          className="h-7 text-xs"
                        />
                      </div>
                      <div>
                        <label className="text-[10px] text-muted-foreground mb-1 block">Fin</label>
                        <Input
                          type="time"
                          value={p.hora_fin || ''}
                          onChange={e => handleUpdatePausa(idx, 'hora_fin', e.target.value)}
                          className="h-7 text-xs"
                        />
                      </div>
                      <div>
                        <label className="text-[10px] text-muted-foreground mb-1 block">Minutos</label>
                        <Input
                          type="number"
                          min="1"
                          max="180"
                          value={p.minutos}
                          onChange={e => handleUpdatePausa(idx, 'minutos', Number(e.target.value))}
                          className="h-7 text-xs"
                        />
                      </div>
                    </div>

                    <div className="flex flex-wrap items-center gap-4 pt-1 border-t border-border/50 text-[11px]">
                      <label className="flex items-center gap-1.5 cursor-pointer">
                        <input
                          type="checkbox"
                          checked={p.es_descontable}
                          onChange={e => handleUpdatePausa(idx, 'es_descontable', e.target.checked)}
                          className="h-3.5 w-3.5 rounded border-border text-primary focus:ring-primary"
                        />
                        <span className={p.es_descontable ? "text-amber-400 font-semibold" : "text-muted-foreground"}>
                          {p.es_descontable ? 'Descontar de nómina' : 'Con goce de sueldo (LFT)'}
                        </span>
                      </label>

                      <label className="flex items-center gap-1.5 cursor-pointer">
                        <input
                          type="checkbox"
                          checked={Boolean(p.requiere_checada)}
                          onChange={e => handleUpdatePausa(idx, 'requiere_checada', e.target.checked)}
                          className="h-3.5 w-3.5 rounded border-border text-primary focus:ring-primary"
                        />
                        <span className="text-muted-foreground">Requiere checada en reloj</span>
                      </label>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>

          {/* Salida Automática Checkbox */}
          <div className="rounded-lg border border-primary/30 p-3 bg-primary/5 space-y-2">
            <label className="flex items-start gap-2.5 cursor-pointer">
              <input
                type="checkbox"
                checked={salidaAutomatica}
                onChange={e => setSalidaAutomatica(e.target.checked)}
                className="mt-0.5 h-4 w-4 rounded border-border text-primary focus:ring-primary"
              />
              <div className="space-y-0.5">
                <span className="text-xs font-bold text-foreground flex items-center gap-1.5">
                  <LogOut className="h-3.5 w-3.5 text-primary" />
                  Salida Automática según Turno (Sin checada manual requerida)
                </span>
                <p className="text-[11px] text-muted-foreground leading-relaxed">
                  Si el trabajador marca entrada y no checa salida, el sistema cerrará automáticamente la jornada con la hora de salida del turno ({horaSalida}), eliminando la incidencia de omisión. Si se registra una checada manual posterior, se canalizará a RRHH como posible tiempo extra.
                </p>
              </div>
            </label>
          </div>

          {/* Tolerancias */}
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="text-xs font-semibold text-muted-foreground uppercase tracking-wider mb-1 block">
                Tolerancia Gracia (min)
              </label>
              <Input
                type="number"
                min="0"
                max="60"
                value={tolerancia}
                onChange={e => setTolerancia(Number(e.target.value))}
                required
              />
              <span className="text-[10px] text-muted-foreground">Normal sin descuento</span>
            </div>
            <div>
              <label className="text-xs font-semibold text-muted-foreground uppercase tracking-wider mb-1 block">
                Retardo Mayor (min)
              </label>
              <Input
                type="number"
                min="5"
                max="120"
                value={retardoMayor}
                onChange={e => setRetardoMayor(Number(e.target.value))}
                required
              />
              <span className="text-[10px] text-muted-foreground">Genera incidencia</span>
            </div>
          </div>

          {/* Días laborales */}
          <div>
            <label className="text-xs font-semibold text-muted-foreground uppercase tracking-wider mb-1.5 block">
              Días Laborales
            </label>
            <div className="flex items-center justify-between gap-1">
              {DAYS.map(day => {
                const active = diasLaborales.includes(day.id);
                return (
                  <button
                    key={day.id}
                    type="button"
                    onClick={() => toggleDay(day.id)}
                    className={`flex-1 py-1.5 text-xs font-medium rounded border transition-colors ${
                      active
                        ? 'bg-primary text-primary-foreground border-primary'
                        : 'bg-muted/30 text-muted-foreground border-border hover:bg-muted/60'
                    }`}
                  >
                    {day.label}
                  </button>
                );
              })}
            </div>
          </div>

          <DialogFooter className="pt-2">
            <Button type="button" variant="ghost" size="sm" onClick={onClose}>
              Cancelar
            </Button>
            <Button type="submit" size="sm" disabled={isSubmitting}>
              {isSubmitting ? 'Guardando...' : shiftToEdit ? 'Guardar Cambios' : 'Crear Turno'}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
};
