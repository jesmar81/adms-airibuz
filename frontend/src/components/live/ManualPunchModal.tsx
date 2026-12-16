import React, { useState, useEffect } from 'react';
import {
  X,
  Fingerprint,
  Calendar,
  Clock,
  ShieldCheck,
  AlertTriangle,
  CheckCircle2,
  FileEdit,
  Loader2,
} from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { getUsers } from '@/api/users';
import { createManualPunch } from '@/api/attendances';
import type { BiometricUser } from '@/types';

interface ManualPunchModalProps {
  isOpen: boolean;
  onClose: () => void;
  onSuccess?: () => void;
}

const COMMON_REASONS = [
  'Olvido de registrar checada al ingreso',
  'Olvido de registrar checada a la salida',
  'Falla de lectura dactilar en reloj SilkFP',
  'Comisión de trabajo fuera de planta / viaje',
  'Reunión extraordinaria con clientes / proveedores',
  'Ajuste autorizado por Supervisor de Turno',
  'Falla eléctrica o reinicio de terminal',
];

export const ManualPunchModal: React.FC<ManualPunchModalProps> = ({
  isOpen,
  onClose,
  onSuccess,
}) => {
  const [users, setUsers] = useState<BiometricUser[]>([]);
  const [selectedPin, setSelectedPin] = useState('');
  const [punchTime, setPunchTime] = useState(() => {
    const now = new Date();
    // Formato local YYYY-MM-DDTHH:mm
    const tzOffset = now.getTimezoneOffset() * 60000;
    const localISOTime = new Date(now.getTime() - tzOffset).toISOString().slice(0, 16);
    return localISOTime;
  });
  const [status, setStatus] = useState<number>(0);
  const [manualReason, setManualReason] = useState(COMMON_REASONS[0]);
  const [customReason, setCustomReason] = useState('');
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  useEffect(() => {
    if (isOpen) {
      getUsers().then(res => {
        setUsers(res.items);
        if (res.items.length > 0 && !selectedPin) {
          setSelectedPin(res.items[0].pin);
        }
      }).catch(() => {});
    }
  }, [isOpen]);

  if (!isOpen) return null;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMsg(null);

    if (!selectedPin.trim()) {
      setErrorMsg('Debe seleccionar o indicar el PIN del colaborador.');
      return;
    }

    const finalReason = customReason.trim() ? customReason.trim() : manualReason;
    if (!finalReason) {
      setErrorMsg('Debe especificar el motivo de auditoría para registrar la checada manual.');
      return;
    }

    setIsSubmitting(true);
    try {
      // Convertir datetime-local a ISO con formato aceptado por el backend
      const dateObj = new Date(punchTime);
      const isoString = dateObj.toISOString();

      await createManualPunch({
        pin: selectedPin.trim(),
        punch_time: isoString,
        status: Number(status),
        manual_reason: finalReason,
      });

      if (onSuccess) {
        onSuccess();
      }
      onClose();
    } catch (err: any) {
      setErrorMsg(err.message || 'Error al registrar la checada manual.');
    } finally {
      setIsSubmitting(false);
    }
  };

  const selectedUserObj = users.find(u => u.pin === selectedPin);

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/70 backdrop-blur-sm animate-fade-in">
      <div className="relative w-full max-w-lg rounded-2xl border border-border/90 bg-card p-6 shadow-2xl space-y-5 max-h-[90vh] overflow-y-auto">
        {/* Header */}
        <div className="flex items-center justify-between border-b border-border/70 pb-4">
          <div className="flex items-center space-x-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-amber-500/10 text-amber-400 border border-amber-500/20">
              <FileEdit className="h-5 w-5" />
            </div>
            <div>
              <h2 className="text-base font-bold text-foreground">
                Registrar Checada Manual
              </h2>
              <p className="text-xs text-muted-foreground">
                Corrección de omisión con firma de auditoría
              </p>
            </div>
          </div>
          <button
            onClick={onClose}
            className="rounded-lg p-1 text-muted-foreground hover:bg-muted hover:text-foreground transition-colors"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        {/* Audit Notice */}
        <div className="rounded-xl border border-amber-500/20 bg-amber-500/5 p-3 text-xs text-amber-300 flex items-start gap-2.5">
          <ShieldCheck className="h-4 w-4 shrink-0 mt-0.5 text-amber-400" />
          <span>
            Esta acción quedará grabada con el nombre del usuario conectado en la auditoría y recalculará automáticamente la pre-nómina de ese día.
          </span>
        </div>

        {errorMsg && (
          <div className="rounded-xl border border-rose-500/30 bg-rose-500/10 p-3 text-xs text-rose-400 flex items-center gap-2">
            <AlertTriangle className="h-4 w-4 shrink-0" />
            <span>{errorMsg}</span>
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-4">
          {/* Employee Selection */}
          <div className="space-y-1.5">
            <label className="text-xs font-semibold text-foreground">
              Colaborador (PIN o Nombre)
            </label>
            <select
              value={selectedPin}
              onChange={e => setSelectedPin(e.target.value)}
              className="w-full rounded-lg border border-border/80 bg-background px-3 py-2 text-xs text-foreground focus:border-primary focus:outline-none focus:ring-1 focus:ring-primary"
            >
              {users.map(u => (
                <option key={u.id} value={u.pin}>
                  PIN {u.pin} - {u.nombres ? `${u.nombres} ${u.apellido_paterno || ''}` : u.name || u.nombre_reloj}
                </option>
              ))}
            </select>
            {selectedUserObj && (
              <div className="text-[11px] text-muted-foreground flex items-center gap-2 mt-1">
                <span className="font-mono">RFC: {selectedUserObj.rfc || 'N/A'}</span>
                <span>•</span>
                <span className="font-mono">NSS: {selectedUserObj.nss_imss || 'N/A'}</span>
              </div>
            )}
          </div>

          {/* Date & Time */}
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div className="space-y-1.5">
              <label className="text-xs font-semibold text-foreground flex items-center gap-1.5">
                <Clock className="h-3.5 w-3.5 text-primary" />
                Fecha y Hora de la Checada
              </label>
              <input
                type="datetime-local"
                value={punchTime}
                onChange={e => setPunchTime(e.target.value)}
                required
                className="w-full rounded-lg border border-border/80 bg-background px-3 py-2 text-xs font-mono text-foreground focus:border-primary focus:outline-none focus:ring-1 focus:ring-primary"
              />
            </div>

            {/* Punch Status */}
            <div className="space-y-1.5">
              <label className="text-xs font-semibold text-foreground">
                Tipo de Checada
              </label>
              <select
                value={status}
                onChange={e => setStatus(Number(e.target.value))}
                className="w-full rounded-lg border border-border/80 bg-background px-3 py-2 text-xs text-foreground focus:border-primary focus:outline-none focus:ring-1 focus:ring-primary"
              >
                <option value={0}>0 - Entrada Laboral</option>
                <option value={1}>1 - Salida Laboral</option>
                <option value={2}>2 - Salida a Comer</option>
                <option value={3}>3 - Regreso de Comer</option>
                <option value={6}>6 - Salida a Descanso</option>
                <option value={7}>7 - Regreso de Descanso</option>
                <option value={4}>4 - Entrada Tiempo Extra</option>
                <option value={5}>5 - Salida Tiempo Extra</option>
              </select>
            </div>
          </div>

          {/* Reason */}
          <div className="space-y-1.5">
            <label className="text-xs font-semibold text-foreground">
              Motivo de Justificación (Auditoría)
            </label>
            <select
              value={manualReason}
              onChange={e => {
                setManualReason(e.target.value);
                if (e.target.value !== 'Otro') {
                  setCustomReason('');
                }
              }}
              className="w-full rounded-lg border border-border/80 bg-background px-3 py-2 text-xs text-foreground focus:border-primary focus:outline-none focus:ring-1 focus:ring-primary"
            >
              {COMMON_REASONS.map((r, i) => (
                <option key={i} value={r}>
                  {r}
                </option>
              ))}
              <option value="Otro">Otro motivo personalizado...</option>
            </select>
          </div>

          {manualReason === 'Otro' && (
            <div className="space-y-1.5 animate-slide-down">
              <label className="text-xs font-semibold text-foreground">
                Especifique el motivo:
              </label>
              <textarea
                value={customReason}
                onChange={e => setCustomReason(e.target.value)}
                rows={2}
                placeholder="Describa la causa de la checada manual..."
                className="w-full rounded-lg border border-border/80 bg-background px-3 py-2 text-xs text-foreground focus:border-primary focus:outline-none focus:ring-1 focus:ring-primary"
              />
            </div>
          )}

          {/* Action Buttons */}
          <div className="flex items-center justify-end space-x-2 pt-3 border-t border-border/70">
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={onClose}
              disabled={isSubmitting}
            >
              Cancelar
            </Button>
            <Button
              type="submit"
              size="sm"
              disabled={isSubmitting}
              className="bg-amber-600 hover:bg-amber-500 text-white font-medium flex items-center gap-1.5 shadow-md shadow-amber-600/20"
            >
              {isSubmitting ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" />
                  <span>Guardando...</span>
                </>
              ) : (
                <>
                  <CheckCircle2 className="h-4 w-4" />
                  <span>Autorizar y Registrar</span>
                </>
              )}
            </Button>
          </div>
        </form>
      </div>
    </div>
  );
};
