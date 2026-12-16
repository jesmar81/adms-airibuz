import React, { useState, useEffect } from 'react';
import { fechaMx } from '@/lib/utils';
import { CalendarClock, UserCheck } from 'lucide-react';
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription, DialogFooter } from '@/components/ui/dialog';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { assignShift } from '@/api/shifts';
import type { Shift, BiometricUser } from '@/types';

interface ShiftAssignModalProps {
  shifts: Shift[];
  users: BiometricUser[];
  open: boolean;
  onClose: () => void;
  onSuccess?: () => void;
  initialUserId?: string | null;
}

export const ShiftAssignModal: React.FC<ShiftAssignModalProps> = ({
  shifts,
  users,
  open,
  onClose,
  onSuccess,
  initialUserId,
}) => {
  const [selectedUserId, setSelectedUserId] = useState(initialUserId || users[0]?.id || '');
  const [selectedShiftId, setSelectedShiftId] = useState(shifts[0]?.id || '');
  const [startDate, setStartDate] = useState(fechaMx());
  const [isSubmitting, setIsSubmitting] = useState(false);

  useEffect(() => {
    if (initialUserId) {
      setSelectedUserId(initialUserId);
      const user = users.find(u => u.id === initialUserId);
      if (user && user.shift_id) {
        setSelectedShiftId(user.shift_id);
      }
    } else if (users.length > 0 && !selectedUserId) {
      setSelectedUserId(users[0].id);
    }
    if (shifts.length > 0 && !selectedShiftId) {
      setSelectedShiftId(shifts[0].id);
    }
  }, [initialUserId, open, users, shifts]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const userIdToAssign = selectedUserId || users[0]?.id;
    const shiftIdToAssign = selectedShiftId || shifts[0]?.id;

    if (!userIdToAssign || !shiftIdToAssign) return;

    setIsSubmitting(true);
    try {
      await assignShift({
        user_id: userIdToAssign,
        shift_id: shiftIdToAssign,
        start_date: startDate,
        end_date: null,
      });
      onSuccess?.();
      onClose();
    } catch (err) {
      alert('Error asignando turno al colaborador.');
      console.error(err);
    } finally {
      setIsSubmitting(false);
    }
  };

  const selectedUserObj = users.find(u => u.id === selectedUserId);

  return (
    <Dialog open={open} onOpenChange={isOpen => !isOpen && onClose()}>
      <DialogContent className="max-w-md">
        <DialogHeader>
          <div className="flex items-center space-x-2">
            <CalendarClock className="h-5 w-5 text-primary" />
            <DialogTitle>Asignación de Horario / Turno</DialogTitle>
          </div>
          <DialogDescription>
            Asigna un turno de trabajo a un colaborador para el cómputo automático de horas, comidas, retardos y salidas automáticas.
          </DialogDescription>
        </DialogHeader>

        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label className="text-xs font-semibold text-muted-foreground uppercase tracking-wider mb-1 block">
              Colaborador *
            </label>
            <select
              value={selectedUserId}
              onChange={e => setSelectedUserId(e.target.value)}
              className="h-9 w-full rounded-md border border-input bg-card px-2 text-xs font-medium text-foreground cursor-pointer focus:outline-none focus:ring-1 focus:ring-primary"
            >
              {users.map(u => (
                <option key={u.id} value={u.id}>
                  PIN {u.pin} — {u.nombres ? `${u.nombres} ${u.apellido_paterno || ''}`.trim() : (u.nombre_reloj || u.name)}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label className="text-xs font-semibold text-muted-foreground uppercase tracking-wider mb-1 block">
              Turno Laboral a Asignar *
            </label>
            <select
              value={selectedShiftId}
              onChange={e => setSelectedShiftId(e.target.value)}
              className="h-9 w-full rounded-md border border-input bg-card px-2 text-xs font-medium text-foreground cursor-pointer focus:outline-none focus:ring-1 focus:ring-primary"
            >
              {shifts.map(s => (
                <option key={s.id} value={s.id}>
                  {s.nombre} ({s.hora_entrada.substring(0, 5)} - {s.hora_salida.substring(0, 5)}) {s.salida_automatica ? '⚡ Auto' : ''}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label className="text-xs font-semibold text-muted-foreground uppercase tracking-wider mb-1 block">
              Fecha de Inicio de Vigencia *
            </label>
            <Input
              type="date"
              value={startDate}
              onChange={e => setStartDate(e.target.value)}
              required
            />
            <span className="text-[10px] text-muted-foreground">
              A partir de esta fecha se evaluarán las checadas con este horario.
            </span>
          </div>

          <DialogFooter className="pt-2">
            <Button type="button" variant="ghost" size="sm" onClick={onClose}>
              Cancelar
            </Button>
            <Button type="submit" size="sm" disabled={isSubmitting}>
              {isSubmitting ? 'Asignando...' : 'Asignar Turno'}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
};
