import React, { useEffect, useState } from 'react';
import { CalendarClock, LogOut, Utensils } from 'lucide-react';
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription, DialogFooter } from '@/components/ui/dialog';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Switch } from '@/components/ui/switch';
import { createShift, updateShift } from '@/api/shifts';
import { DIAS, type DaySchedule } from '@/api/labor';
import type { Shift } from '@/types';

interface ShiftFormModalProps {
  open: boolean;
  onClose: () => void;
  /** Al crear, recibe el turno nuevo para abrir su horario por día. */
  onSuccess?: (savedShift: Shift, created: boolean) => void;
  shiftToEdit?: Shift | null;
}

/**
 * Reglas del turno (nombre, tolerancia, retardo mayor, salida automática).
 * El horario se captura SOLO en "Horario por día"; al crear, el horario base genera esos días.
 */
export const ShiftFormModal: React.FC<ShiftFormModalProps> = ({ open, onClose, onSuccess, shiftToEdit }) => {
  const editing = Boolean(shiftToEdit);
  const [nombre, setNombre] = useState('');
  const [tolerancia, setTolerancia] = useState(10);
  const [retardoMayor, setRetardoMayor] = useState(30);
  const [salidaAutomatica, setSalidaAutomatica] = useState(false);
  const [isActive, setIsActive] = useState(true);

  // Horario base (solo alta)
  const [entrada, setEntrada] = useState('08:00');
  const [salida, setSalida] = useState('17:00');
  const [conComida, setConComida] = useState(true);
  const [comidaIni, setComidaIni] = useState('13:00');
  const [comidaFin, setComidaFin] = useState('14:00');
  const [dias, setDias] = useState<number[]>([1, 2, 3, 4, 5]);

  const [error, setError] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  useEffect(() => {
    if (!open) return;
    setError(null);
    setNombre(shiftToEdit?.nombre ?? '');
    setTolerancia(shiftToEdit?.tolerancia_minutos ?? 10);
    setRetardoMayor(shiftToEdit?.retardo_mayor_minutos ?? 30);
    setSalidaAutomatica(Boolean(shiftToEdit?.salida_automatica));
    setIsActive(shiftToEdit?.is_active ?? true);
    setEntrada('08:00');
    setSalida('17:00');
    setConComida(true);
    setComidaIni('13:00');
    setComidaFin('14:00');
    setDias([1, 2, 3, 4, 5]);
  }, [open, shiftToEdit]);

  const toggleDia = (d: number) => setDias(prev => (prev.includes(d) ? prev.filter(x => x !== d) : [...prev, d].sort()));

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setIsSubmitting(true);
    setError(null);
    const reglas = {
      nombre: nombre.trim(),
      tolerancia_minutos: tolerancia,
      retardo_mayor_minutos: retardoMayor,
      salida_automatica: salidaAutomatica,
      is_active: isActive,
    };
    try {
      if (shiftToEdit) {
        onSuccess?.(await updateShift(shiftToEdit.id, reglas), false);
      } else {
        const diasPayload: DaySchedule[] = dias.map(d => ({
          dia_semana: d,
          hora_entrada: entrada,
          hora_salida: salida,
          hora_inicio_comida: conComida ? comidaIni : null,
          hora_fin_comida: conComida ? comidaFin : null,
          minutos_comida: 0, // el servidor lo deriva de inicio/fin
          comida_descontable: true,
          hora_inicio_descanso: null,
          hora_fin_descanso: null,
          minutos_descanso: 0,
          descanso_descontable: false,
        }));
        onSuccess?.(await createShift({ ...reglas, dias: diasPayload }), true);
      }
      onClose();
    } catch (err: any) {
      const det = err?.data?.detail;
      setError(typeof det === 'object' && det?.mensaje ? det.mensaje : err.message);
    } finally {
      setIsSubmitting(false);
    }
  };

  const num = (v: string) => Math.max(0, parseInt(v, 10) || 0);

  return (
    <Dialog open={open} onOpenChange={o => !o && onClose()}>
      <DialogContent className="max-w-lg">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2">
            <CalendarClock className="h-4 w-4 text-primary" /> {editing ? 'Editar turno' : 'Nuevo turno'}
          </DialogTitle>
          <DialogDescription>
            {editing
              ? 'Reglas del turno. Entrada, salida, comida y descanso se cambian en "Horario por día".'
              : 'Define las reglas y un horario base. Después podrás ajustar cada día (sábado distinto, descanso, etc.) en "Horario por día".'}
          </DialogDescription>
        </DialogHeader>

        <form onSubmit={handleSubmit} className="space-y-4">
          <div className="space-y-1.5">
            <label className="text-xs font-medium">Nombre</label>
            <Input value={nombre} onChange={e => setNombre(e.target.value)} required minLength={2} maxLength={100} />
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div className="space-y-1.5">
              <label className="text-xs font-medium">Tolerancia (min)</label>
              <Input type="number" min={0} max={120} value={tolerancia} onChange={e => setTolerancia(num(e.target.value))} />
              <p className="text-[10px] text-muted-foreground">Dentro de la tolerancia no hay descuento; fuera de ella se descuenta todo el retraso.</p>
            </div>
            <div className="space-y-1.5">
              <label className="text-xs font-medium">Retardo mayor desde (min)</label>
              <Input type="number" min={0} max={600} value={retardoMayor} onChange={e => setRetardoMayor(num(e.target.value))} />
            </div>
          </div>

          {!editing && (
            <div className="rounded-lg border border-border/70 p-3 space-y-3">
              <div className="grid grid-cols-2 gap-3">
                <div className="space-y-1.5">
                  <label className="text-xs font-medium">Entrada</label>
                  <Input type="time" value={entrada} onChange={e => setEntrada(e.target.value)} required />
                </div>
                <div className="space-y-1.5">
                  <label className="text-xs font-medium">Salida</label>
                  <Input type="time" value={salida} onChange={e => setSalida(e.target.value)} required />
                </div>
              </div>
              <div className="flex items-center justify-between">
                <span className="text-xs font-medium flex items-center gap-1.5">
                  <Utensils className="h-3.5 w-3.5 text-amber-400" /> Comida (no pagada)
                </span>
                <Switch checked={conComida} onCheckedChange={setConComida} />
              </div>
              {conComida && (
                <div className="grid grid-cols-2 gap-3">
                  <Input type="time" value={comidaIni} onChange={e => setComidaIni(e.target.value)} />
                  <Input type="time" value={comidaFin} onChange={e => setComidaFin(e.target.value)} />
                </div>
              )}
              <div className="flex flex-wrap gap-1.5">
                {[1, 2, 3, 4, 5, 6, 7].map(d => (
                  <button
                    key={d}
                    type="button"
                    onClick={() => toggleDia(d)}
                    className={`px-2.5 py-1 rounded text-xs border ${dias.includes(d) ? 'bg-primary text-primary-foreground border-primary' : 'border-border text-muted-foreground'}`}
                  >
                    {DIAS[d].substring(0, 3)}
                  </button>
                ))}
              </div>
            </div>
          )}

          <div className="flex items-center justify-between">
            <span className="text-xs font-medium flex items-center gap-1.5">
              <LogOut className="h-3.5 w-3.5" /> Salida automática si no checa salida
            </span>
            <Switch checked={salidaAutomatica} onCheckedChange={setSalidaAutomatica} />
          </div>
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium">Turno activo</span>
            <Switch checked={isActive} onCheckedChange={setIsActive} />
          </div>

          {error && <div className="text-xs rounded border border-rose-500/40 bg-rose-500/10 text-rose-300 px-3 py-2">{error}</div>}

          <DialogFooter>
            <Button type="button" variant="ghost" onClick={onClose}>Cancelar</Button>
            <Button type="submit" disabled={isSubmitting || (!editing && dias.length === 0)}>
              {isSubmitting ? 'Guardando…' : editing ? 'Guardar reglas' : 'Crear turno'}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
};
