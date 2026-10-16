import React, { useState, useEffect } from 'react';
import { Fingerprint, CheckCircle2, Loader2, AlertCircle, Sparkles, Plus, Check, RotateCcw } from 'lucide-react';
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription, DialogFooter } from '@/components/ui/dialog';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import { FingerprintVisualizer, FINGERS } from './FingerprintVisualizer';
import { enrollFingerprint, getUsers } from '@/api/users';
import type { BiometricUser, Device } from '@/types';

interface UserEnrollModalProps {
  user: BiometricUser | null;
  devices: Device[];
  open: boolean;
  onClose: () => void;
  onEnrollSuccess?: () => void;
}

export const UserEnrollModal: React.FC<UserEnrollModalProps> = ({
  user,
  devices,
  open,
  onClose,
  onEnrollSuccess,
}) => {
  const [selectedFids, setSelectedFids] = useState<number[]>([]);
  const [localEnrolledFids, setLocalEnrolledFids] = useState<number[]>([]);
  const [selectedDeviceId, setSelectedDeviceId] = useState<string>('');
  const [enrollStep, setEnrollStep] = useState<'idle' | 'waiting_finger' | 'completed' | 'error'>('idle');
  const [statusMessage, setStatusMessage] = useState('');
  const [justEnrolledFids, setJustEnrolledFids] = useState<number[]>([]);

  // Reset y sincronización cada vez que abre el modal o cambia el trabajador
  useEffect(() => {
    if (open && user) {
      const currentEnrolled = user.enrolled_fids || [];
      setLocalEnrolledFids(currentEnrolled);
      setEnrollStep('idle');
      setStatusMessage('');
      setJustEnrolledFids([]);

      // Preseleccionar el primer dedo disponible (preferencia índice derecho FID 6 o pulgar FID 5)
      const preferredOrder = [6, 1, 5, 0, 7, 2, 8, 3, 9, 4];
      const nextAvailable = preferredOrder.find(f => !currentEnrolled.includes(f));
      if (nextAvailable !== undefined) {
        setSelectedFids([nextAvailable]);
      } else {
        setSelectedFids([6]);
      }

      if (devices.length > 0) {
        setSelectedDeviceId(user.device_id || devices[0].id);
      }
    }
  }, [open, user, devices]);

  const handleToggleFid = (fid: number) => {
    if (enrollStep === 'waiting_finger') return;

    setSelectedFids(prev => {
      if (prev.includes(fid)) {
        return prev.filter(f => f !== fid);
      } else {
        return [...prev, fid];
      }
    });
  };

  const handleSelectAllIndices = () => {
    setSelectedFids([1, 6]);
  };

  const handleSelectAllPulgares = () => {
    setSelectedFids([0, 5]);
  };

  const handleClearSelection = () => {
    setSelectedFids([]);
  };

  // Polling activo mientras está esperando la captura de la huella en el reloj
  useEffect(() => {
    if (!open || !user || enrollStep !== 'waiting_finger') return;

    const interval = setInterval(async () => {
      try {
        const res = await getUsers({ search: user.pin });
        const matched = res.items.find(u => u.pin === user.pin);
        if (matched && matched.enrolled_fids) {
          const dbFids = matched.enrolled_fids;
          setLocalEnrolledFids(dbFids);
          // Dedos recién detectados en la BD
          const newlyFound = selectedFids.filter(fid => dbFids.includes(fid));
          if (newlyFound.length > 0) {
            setJustEnrolledFids(newlyFound);
            onEnrollSuccess?.();
            if (newlyFound.length >= selectedFids.length) {
              setEnrollStep('completed');
              setStatusMessage(
                `¡Huella(s) transmitida(s) por el reloj y guardada(s) con éxito en la base de datos! (${dbFids.length} dedos registrados en total).`
              );
            } else {
              setStatusMessage(
                `¡${newlyFound.length} de ${selectedFids.length} dedos guardados en BD! Coloque el siguiente dedo en el sensor óptico del reloj...`
              );
            }
          }
        }
      } catch {
        // Silencioso en caso de error transitorio de red
      }
    }, 2500);

    return () => clearInterval(interval);
  }, [open, user, enrollStep, selectedFids, onEnrollSuccess]);

  const checkDbNow = async () => {
    if (!user) return;
    try {
      const res = await getUsers({ search: user.pin });
      const matched = res.items.find(u => u.pin === user.pin);
      if (matched && matched.enrolled_fids) {
        setLocalEnrolledFids(matched.enrolled_fids);
        onEnrollSuccess?.();
      }
    } catch {}
  };

  const handleStartEnrollment = async () => {
    if (!user || selectedFids.length === 0) return;
    const targetDevId = selectedDeviceId || user.device_id || devices[0]?.id;
    if (!targetDevId) {
      alert('Seleccione una terminal receptora para enrolar');
      return;
    }

    setEnrollStep('waiting_finger');
    setStatusMessage(`Encolando directivas ENROLL_FP para ${selectedFids.length} dedo(s) hacia el reloj SilkFP-100TA...`);

    try {
      // Despachar comando ENROLL_FP hacia la terminal por cada dedo seleccionado
      for (const fid of selectedFids) {
        await enrollFingerprint(user.pin, targetDevId, fid);
      }

      setStatusMessage(
        selectedFids.length === 1
          ? `Comando despachado. Coloque el dedo seleccionado en el sensor óptico del reloj (3 veces). Esperando captura...`
          : `Comandos despachados para ${selectedFids.length} dedos. Coloque el primer dedo en el sensor del reloj (3 veces)...`
      );
      // Notificar al componente padre para que sepa que la orden fue encolada
      onEnrollSuccess?.();
    } catch (err: any) {
      setEnrollStep('error');
      setStatusMessage(err.message || 'Error al despachar la directiva de enrolamiento a la terminal.');
    }
  };

  const handleEnrollMore = () => {
    setEnrollStep('idle');
    setStatusMessage('');
    setJustEnrolledFids([]);
    // Preseleccionar el siguiente dedo disponible
    const preferredOrder = [6, 1, 5, 0, 7, 2, 8, 3, 9, 4];
    const nextAvailable = preferredOrder.find(f => !localEnrolledFids.includes(f));
    if (nextAvailable !== undefined) {
      setSelectedFids([nextAvailable]);
    } else {
      setSelectedFids([]);
    }
  };

  if (!open || !user) return null;

  const selectedFingerNames = selectedFids
    .map(fid => FINGERS.find(f => f.fid === fid)?.name)
    .filter(Boolean);

  return (
    <Dialog open={open} onOpenChange={isOpen => !isOpen && onClose()}>
      <DialogContent className="max-w-2xl max-h-[92vh] overflow-y-auto">
        <DialogHeader>
          <div className="flex items-center space-x-2">
            <Fingerprint className="h-5 w-5 text-primary" />
            <DialogTitle>Enrolamiento Biométrico Multidedo (SilkID)</DialogTitle>
          </div>
          <DialogDescription>
            Colaborador: <strong className="text-foreground">{user.nombres ? `${user.nombres} ${user.apellido_paterno || ''}`.trim() : user.name}</strong> (PIN: {user.pin})
            {' — '}
            <span className="text-emerald-400 font-semibold">{localEnrolledFids.length} de 10 dedos enrolados</span>
          </DialogDescription>
        </DialogHeader>

        <div className="space-y-4">
          {/* Target Terminal Selector */}
          <div className="flex flex-col sm:flex-row items-stretch sm:items-center justify-between gap-2 rounded-lg bg-muted/40 p-3 border border-border/70">
            <span className="text-xs font-semibold text-muted-foreground uppercase tracking-wider">
              Terminal SilkFP-100TA Receptora
            </span>
            <select
              value={selectedDeviceId}
              onChange={e => setSelectedDeviceId(e.target.value)}
              className="h-8 rounded-md border border-input bg-card px-2 text-xs font-medium text-foreground cursor-pointer focus:outline-none focus:ring-1 focus:ring-primary"
            >
              {devices.map(dev => (
                <option key={dev.id} value={dev.id}>
                  {dev.alias} ({dev.ip_address || dev.sn})
                </option>
              ))}
            </select>
          </div>

          {/* Quick Selection Shortcuts */}
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border/60 pb-2">
            <label className="text-xs font-semibold text-muted-foreground uppercase tracking-wider block">
              1. Selecciona los dedos a enrolar (Puedes marcar uno o varios a la vez):
            </label>
            <div className="flex items-center gap-1.5">
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={handleSelectAllIndices}
                className="h-6 px-2 text-[10px] font-medium"
                title="Seleccionar Índice Izquierdo (FID 1) e Índice Derecho (FID 6)"
              >
                Ambos Índices
              </Button>
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={handleSelectAllPulgares}
                className="h-6 px-2 text-[10px] font-medium"
                title="Seleccionar Pulgar Izquierdo (FID 0) y Pulgar Derecho (FID 5)"
              >
                Ambos Pulgares
              </Button>
              {selectedFids.length > 0 && (
                <Button
                  type="button"
                  variant="ghost"
                  size="sm"
                  onClick={handleClearSelection}
                  className="h-6 px-2 text-[10px] text-muted-foreground hover:text-foreground"
                >
                  Deseleccionar
                </Button>
              )}
            </div>
          </div>

          {/* Fingerprint Visualizer Hand Map */}
          <FingerprintVisualizer
            enrolledFids={localEnrolledFids}
            selectedFids={selectedFids}
            onToggleFid={handleToggleFid}
            readOnly={enrollStep === 'waiting_finger'}
          />

          {/* Selected Fingers Summary */}
          <div className="rounded-lg bg-card/60 p-2.5 border border-border/70 flex flex-col sm:flex-row items-start sm:items-center justify-between gap-2 text-xs">
            <div>
              <span className="text-muted-foreground">Dedos listos para enrolar: </span>
              {selectedFids.length === 0 ? (
                <span className="text-amber-400 italic">Ningún dedo seleccionado. Haz clic sobre los dedos en el diagrama.</span>
              ) : (
                <strong className="text-primary font-semibold">
                  {selectedFingerNames.join(' + ')} ({selectedFids.length})
                </strong>
              )}
            </div>
            {selectedFids.length > 0 && (
              <Badge variant="outline" className="text-[10px] font-mono">
                FIDs: {selectedFids.join(', ')}
              </Badge>
            )}
          </div>

          {/* Active Enrollment Progress State */}
          {enrollStep !== 'idle' && (
            <div className="rounded-xl border border-border/80 bg-card p-4 space-y-3">
              <div className="flex items-center space-x-3">
                {enrollStep === 'waiting_finger' && (
                  <div className="relative flex h-8 w-8 items-center justify-center rounded-full bg-primary/10 text-primary">
                    <Loader2 className="h-4 w-4 animate-spin" />
                  </div>
                )}
                {enrollStep === 'completed' && (
                  <div className="flex h-8 w-8 items-center justify-center rounded-full bg-emerald-500/10 text-emerald-400">
                    <CheckCircle2 className="h-5 w-5" />
                  </div>
                )}
                {enrollStep === 'error' && (
                  <div className="flex h-8 w-8 items-center justify-center rounded-full bg-rose-500/10 text-rose-400">
                    <AlertCircle className="h-5 w-5" />
                  </div>
                )}

                <div className="flex-1">
                  <div className="text-xs font-semibold text-foreground">
                    {enrollStep === 'waiting_finger' && 'Despachando directiva de enrolamiento al reloj...'}
                    {enrollStep === 'completed' && '¡Directiva Despachada Exitosamente!'}
                    {enrollStep === 'error' && 'Error al Despachar Enrolamiento'}
                  </div>
                  <div className="text-[11px] text-muted-foreground font-mono mt-0.5">
                    {statusMessage}
                  </div>
                </div>
              </div>

              {enrollStep === 'completed' && (
                <div className="rounded-lg bg-emerald-500/10 p-2.5 text-xs text-emerald-400 border border-emerald-500/20 flex items-start gap-2">
                  <Sparkles className="h-4 w-4 shrink-0 mt-0.5" />
                  <div>
                    La orden de enrolamiento quedó encolada en el reloj SilkFP-100TA. El colaborador debe poner su dedo <strong>3 veces</strong> en el sensor. 
                    Puedes hacer clic en <strong>"Enrolar Más Dedos"</strong> para agregar otros dedos adicionales para este mismo trabajador.
                  </div>
                </div>
              )}
            </div>
          )}
        </div>

        <DialogFooter className="mt-4 flex flex-col sm:flex-row items-stretch sm:items-center justify-between gap-2">
          {enrollStep === 'completed' ? (
            <div className="flex items-center justify-between w-full">
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={handleEnrollMore}
                className="text-xs flex items-center gap-1.5 border-primary/40 text-primary hover:bg-primary/10"
              >
                <Plus className="h-3.5 w-3.5" />
                Enrolar Más Dedos
              </Button>
              <Button
                type="button"
                onClick={onClose}
                size="sm"
                className="bg-primary text-primary-foreground"
              >
                Finalizar
              </Button>
            </div>
          ) : (
            <div className="flex items-center justify-between space-x-2 w-full">
              {enrollStep === 'waiting_finger' ? (
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  onClick={checkDbNow}
                  className="text-xs flex items-center gap-1.5 border-emerald-500/40 text-emerald-400 hover:bg-emerald-500/10"
                >
                  <RotateCcw className="h-3 w-3" />
                  Comprobar Guardado en BD
                </Button>
              ) : (
                <div />
              )}
              <div className="flex items-center space-x-2">
                <Button type="button" onClick={onClose} variant="ghost" size="sm">
                  Cerrar
                </Button>
                <Button
                  type="button"
                  onClick={handleStartEnrollment}
                  disabled={selectedFids.length === 0 || enrollStep === 'waiting_finger'}
                  size="sm"
                  className="bg-emerald-600 hover:bg-emerald-500 text-white shadow-md shadow-emerald-600/20 flex items-center gap-1.5"
                >
                  <Fingerprint className="h-4 w-4" />
                  {selectedFids.length > 1
                    ? `Enrolar ${selectedFids.length} Dedos Seleccionados`
                    : 'Iniciar Enrolamiento'}
                </Button>
              </div>
            </div>
          )}
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
};
