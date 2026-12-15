import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { AlertCircle, CheckCircle2, Clock, Fingerprint, Loader2, RotateCcw, ShieldCheck, Wifi, WifiOff } from 'lucide-react';
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription, DialogFooter } from '@/components/ui/dialog';
import { Button } from '@/components/ui/button';
import { FingerprintVisualizer, FINGERS } from './FingerprintVisualizer';
import {
  enrollFingerprint,
  getEnrollStatus,
  getFingerprintsByDevice,
  type DeviceFingerprints,
  type EnrollStage,
  type EnrollStatus,
} from '@/api/users';
import type { BiometricUser, Device } from '@/types';

interface UserEnrollModalProps {
  user: BiometricUser | null;
  devices: Device[];
  open: boolean;
  onClose: () => void;
  /** Se llama al CERRAR si se guardó al menos una huella (para refrescar la lista). */
  onEnrollSuccess?: () => void;
}

/** Un dedo dentro de la sesión de enrolamiento. */
interface Step {
  fid: number;
  status: EnrollStatus | null;
  error: string | null;
}

const PREFERRED = [6, 1, 5, 0, 7, 2, 8, 3, 9, 4];
const FINAL: EnrollStage[] = ['aceptada', 'verificada', 'rechazada', 'sin_respuesta'];
const OK: EnrollStage[] = ['aceptada', 'verificada', 'aceptada_sin_plantilla'];
const fingerName = (fid: number) => FINGERS.find(f => f.fid === fid)?.name ?? `Dedo ${fid}`;

const STAGE_UI: Record<EnrollStage, { label: string; cls: string }> = {
  en_cola: { label: 'En cola', cls: 'text-muted-foreground border-border' },
  en_reloj: { label: 'Pon el dedo 3 veces', cls: 'text-sky-300 border-sky-500/40 bg-sky-500/10' },
  aceptada_sin_plantilla: { label: 'Aceptada, subiendo…', cls: 'text-emerald-300 border-emerald-500/30' },
  aceptada: { label: 'Guardada', cls: 'text-emerald-300 border-emerald-500/40 bg-emerald-500/10' },
  verificada: { label: 'Comprobada al checar', cls: 'text-emerald-200 border-emerald-400/60 bg-emerald-500/20' },
  rechazada: { label: 'Rechazada', cls: 'text-rose-300 border-rose-500/40 bg-rose-500/10' },
  sin_respuesta: { label: 'Sin respuesta', cls: 'text-amber-300 border-amber-500/40 bg-amber-500/10' },
};

function elapsed(fromIso: string | null | undefined, now: number): string {
  if (!fromIso) return '';
  const s = Math.max(0, Math.floor((now - new Date(fromIso).getTime()) / 1000));
  return s < 60 ? `${s} s` : `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')} min`;
}

export const UserEnrollModal: React.FC<UserEnrollModalProps> = ({ user, devices, open, onClose, onEnrollSuccess }) => {
  const [deviceId, setDeviceId] = useState('');
  const [selectedFids, setSelectedFids] = useState<number[]>([]);
  const [byDevice, setByDevice] = useState<DeviceFingerprints[]>([]);
  const [steps, setSteps] = useState<Step[]>([]);
  const [running, setRunning] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [now, setNow] = useState(Date.now());
  const savedAny = useRef(false);
  const stepsRef = useRef<Step[]>([]);
  const launching = useRef(false);
  stepsRef.current = steps;

  const pin = user?.pin;
  const deviceOnline = (id: string) => devices.find(d => d.id === id)?.status === 'online';

  const refreshFingerprints = useCallback(async () => {
    if (!pin) return;
    try {
      setByDevice(await getFingerprintsByDevice(pin));
    } catch {
      /* se reintenta en el siguiente ciclo */
    }
  }, [pin]);

  // Inicializar SOLO al abrir o al cambiar de trabajador. (Antes dependía de la lista de relojes y de
  // trabajadores, que la página recarga con cada evento del reloj: eso reiniciaba reloj y dedos.)
  useEffect(() => {
    if (!open || !pin) return;
    const online = devices.filter(d => d.status === 'online');
    const own = devices.find(d => d.id === user?.device_id);
    setDeviceId((own && own.status === 'online' ? own : online[0] ?? own ?? devices[0])?.id ?? '');
    setSteps([]);
    setRunning(false);
    setNotice(null);
    savedAny.current = false;
    refreshFingerprints();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, pin]);

  const enrolledHere = useMemo(() => byDevice.find(d => d.device_id === deviceId)?.fids ?? [], [byDevice, deviceId]);
  const enrolledElsewhere = useMemo(
    () => byDevice.filter(d => d.device_id !== deviceId && d.fids.length > 0),
    [byDevice, deviceId],
  );

  // Al cambiar de reloj (sin sesión en curso) se proponen los dedos que faltan en ESE reloj.
  useEffect(() => {
    if (!open || running) return;
    const next = PREFERRED.find(f => !enrolledHere.includes(f));
    setSelectedFids(next !== undefined ? [next] : []);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [deviceId, open, byDevice.length]);

  // Reloj de pantalla para los contadores.
  useEffect(() => {
    if (!open) return;
    const t = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(t);
  }, [open]);

  const startStep = useCallback(
    async (index: number) => {
      if (!pin || launching.current) return;
      launching.current = true;
      const fid = stepsRef.current[index]?.fid;
      try {
        const st = await enrollFingerprint(pin, deviceId, fid);
        if (st.alta_en_reloj) setNotice('El trabajador no existía en este reloj: se dio de alta con sus datos antes de enrolar.');
        setSteps(prev => prev.map((s, i) => (i === index ? { ...s, status: st, error: null } : s)));
      } catch (err: any) {
        const msg = err?.data?.detail || err.message || 'No se pudo enviar la orden al reloj.';
        setSteps(prev => prev.map((s, i) => (i === index ? { ...s, error: String(msg) } : s)));
        setRunning(false);
      } finally {
        launching.current = false;
      }
    },
    [pin, deviceId],
  );

  // Seguimiento en vivo (cada 2 s): actualiza cada orden abierta y, cuando el dedo actual termina,
  // envía el siguiente. Un solo dedo a la vez por reloj.
  useEffect(() => {
    if (!open) return;
    const t = window.setInterval(async () => {
      const open_ = stepsRef.current.filter(
        s => s.status && !['verificada', 'rechazada', 'sin_respuesta'].includes(s.status.etapa),
      );
      const fresh = await Promise.all(
        open_.map(s => getEnrollStatus(s.status!.command_id).catch(() => s.status!)),
      );
      if (fresh.length) {
        const byId = new Map(fresh.map(f => [f.command_id, f]));
        setSteps(prev => prev.map(s => (s.status && byId.has(s.status.command_id) ? { ...s, status: byId.get(s.status.command_id)! } : s)));
        if (fresh.some(f => OK.includes(f.etapa))) {
          savedAny.current = true;
          refreshFingerprints();
        }
      }
      if (!running || launching.current) return;
      const merged = stepsRef.current.map(s => (s.status && fresh.find(f => f.command_id === s.status!.command_id)) ? { ...s, status: fresh.find(f => f.command_id === s.status!.command_id)! } : s);
      const inProgress = merged.some(s => s.status && !FINAL.includes(s.status.etapa) && s.status.etapa !== 'aceptada_sin_plantilla');
      const nextIdx = merged.findIndex(s => !s.status && !s.error);
      if (!inProgress && nextIdx >= 0) startStep(nextIdx);
      else if (!inProgress && nextIdx < 0) setRunning(false);
    }, 2000);
    return () => window.clearInterval(t);
  }, [open, running, startStep, refreshFingerprints]);

  const handleStart = () => {
    if (!deviceId || selectedFids.length === 0) return;
    const list: Step[] = selectedFids.map(fid => ({ fid, status: null, error: null }));
    stepsRef.current = list;
    setSteps(list);
    setNotice(null);
    setRunning(true);
    startStep(0);
  };

  const handleRetry = (index: number) => {
    const list = steps.map((s, i) => (i === index ? { ...s, status: null, error: null } : s));
    stepsRef.current = list;
    setSteps(list);
    setRunning(true);
    startStep(index);
  };

  const handleClose = () => {
    if (savedAny.current) onEnrollSuccess?.();
    onClose();
  };

  const toggleFid = (fid: number) => {
    if (running) return;
    setSelectedFids(prev => (prev.includes(fid) ? prev.filter(f => f !== fid) : [...prev, fid]));
  };

  if (!open || !user) return null;
  const dev = devices.find(d => d.id === deviceId);
  const busy = running || steps.some(s => s.status && !FINAL.includes(s.status.etapa) && s.status.etapa !== 'aceptada_sin_plantilla');

  return (
    <Dialog open={open} onOpenChange={o => !o && handleClose()}>
      <DialogContent className="max-w-2xl max-h-[92vh] overflow-y-auto">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2">
            <Fingerprint className="h-5 w-5 text-primary" /> Enrolar huellas
          </DialogTitle>
          <DialogDescription>
            {user.nombres ? `${user.nombres} ${user.apellido_paterno || ''}`.trim() : user.name} (PIN {user.pin}) —{' '}
            <span className="text-emerald-400 font-semibold">{enrolledHere.length} dedo(s) en este reloj</span>
          </DialogDescription>
        </DialogHeader>

        <div className="space-y-4">
          {/* Reloj */}
          <div className="rounded-lg bg-muted/40 p-3 border border-border/70 space-y-1.5">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
              <span className="text-xs font-semibold text-muted-foreground uppercase tracking-wider">Reloj donde se enrola</span>
              <select
                value={deviceId}
                disabled={busy}
                onChange={e => setDeviceId(e.target.value)}
                className="h-8 rounded-md border border-input bg-card px-2 text-xs font-medium text-foreground"
              >
                {devices.map(d => (
                  <option key={d.id} value={d.id}>
                    {d.status === 'online' ? '● ' : '○ '}
                    {d.alias} ({d.ip_address || d.sn}) {d.status === 'online' ? '' : '— fuera de línea'}
                  </option>
                ))}
              </select>
            </div>
            {dev && (
              <p className={`text-[11px] flex items-center gap-1 ${deviceOnline(deviceId) ? 'text-emerald-400' : 'text-amber-400'}`}>
                {deviceOnline(deviceId) ? <Wifi className="h-3 w-3" /> : <WifiOff className="h-3 w-3" />}
                {deviceOnline(deviceId)
                  ? 'En línea. El reloj recoge la orden en su siguiente consulta (cada ~20 s).'
                  : 'Fuera de línea: la orden se quedará en cola hasta que el reloj se conecte.'}
              </p>
            )}
            {enrolledElsewhere.length > 0 && (
              <p className="text-[11px] text-muted-foreground">
                En otros relojes:{' '}
                {enrolledElsewhere
                  .map(d => `${devices.find(x => x.id === d.device_id)?.alias ?? 'reloj'}: ${d.fids.map(f => fingerName(f)).join(', ')}`)
                  .join(' · ')}
              </p>
            )}
          </div>

          {/* Dedos */}
          <div className="space-y-2">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="text-xs font-semibold text-muted-foreground uppercase tracking-wider">Dedos a enrolar</span>
              <div className="flex gap-1.5">
                <Button type="button" variant="outline" size="sm" disabled={busy} className="h-6 px-2 text-[10px]" onClick={() => setSelectedFids([6, 1])}>
                  Ambos índices
                </Button>
                <Button type="button" variant="outline" size="sm" disabled={busy} className="h-6 px-2 text-[10px]" onClick={() => setSelectedFids([5, 0])}>
                  Ambos pulgares
                </Button>
                {selectedFids.length > 0 && (
                  <Button type="button" variant="ghost" size="sm" disabled={busy} className="h-6 px-2 text-[10px]" onClick={() => setSelectedFids([])}>
                    Quitar selección
                  </Button>
                )}
              </div>
            </div>
            <FingerprintVisualizer enrolledFids={enrolledHere} selectedFids={selectedFids} onToggleFid={toggleFid} readOnly={busy} />
            <div className="rounded-lg bg-card/60 p-2.5 border border-border/70 text-xs">
              {selectedFids.length === 0 ? (
                <span className="text-amber-400">Haz clic en los dedos del diagrama para elegir cuáles enrolar.</span>
              ) : (
                <span>
                  Se enrolarán <strong className="text-primary">{selectedFids.length}</strong>, uno por uno y en este orden:{' '}
                  {selectedFids.map((f, i) => (
                    <span key={f}>
                      {i > 0 && ' → '}
                      <strong>{fingerName(f)}</strong>
                      {enrolledHere.includes(f) && <span className="text-amber-400"> (ya existe: se reemplaza)</span>}
                    </span>
                  ))}
                </span>
              )}
            </div>
          </div>

          {/* Progreso en vivo */}
          {steps.length > 0 && (
            <div className="rounded-xl border border-border/80 bg-card p-3 space-y-2">
              <div className="text-xs font-semibold flex items-center gap-1.5">
                <Clock className="h-3.5 w-3.5 text-primary" /> Progreso en vivo
              </div>
              {steps.map((s, i) => {
                const st = s.status;
                const ui = st ? STAGE_UI[st.etapa] : null;
                return (
                  <div key={s.fid} className="rounded-lg border border-border/70 p-2.5 space-y-1">
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-xs font-semibold flex items-center gap-1.5">
                        {st && (st.etapa === 'en_reloj' || st.etapa === 'en_cola' || st.etapa === 'aceptada_sin_plantilla') && (
                          <Loader2 className="h-3.5 w-3.5 animate-spin text-sky-400" />
                        )}
                        {st && (st.etapa === 'aceptada' || st.etapa === 'verificada') && <CheckCircle2 className="h-3.5 w-3.5 text-emerald-400" />}
                        {(s.error || (st && (st.etapa === 'rechazada' || st.etapa === 'sin_respuesta'))) && (
                          <AlertCircle className="h-3.5 w-3.5 text-rose-400" />
                        )}
                        {i + 1}. {fingerName(s.fid)}
                      </span>
                      {ui ? (
                        <span className={`text-[10px] font-semibold rounded border px-1.5 py-0.5 ${ui.cls}`}>{ui.label}</span>
                      ) : (
                        <span className="text-[10px] text-muted-foreground">{s.error ? 'Error' : 'Esperando turno'}</span>
                      )}
                    </div>
                    {s.error && <p className="text-[11px] text-rose-300">{s.error}</p>}
                    {st && (
                      <>
                        <p className="text-[11px] text-muted-foreground">
                          {st.mensaje}
                          {st.etapa === 'en_cola' && ` (${elapsed(st.creada_en, now)})`}
                          {st.etapa === 'en_reloj' && ` (${elapsed(st.enviada_en, now)})`}
                        </p>
                        {st.plantilla && (
                          <p className="text-[11px] text-emerald-300/90">
                            Plantilla recibida del reloj: {st.plantilla.tamano_bytes.toLocaleString('es-MX')} bytes.
                          </p>
                        )}
                        {st.etapa === 'aceptada' && (
                          <p className="text-[11px] text-sky-300 flex items-center gap-1">
                            <ShieldCheck className="h-3 w-3" /> Para comprobarla, pide al trabajador que cheque una vez con ese dedo.
                          </p>
                        )}
                      </>
                    )}
                    {(s.error || (st && (st.etapa === 'rechazada' || st.etapa === 'sin_respuesta'))) && !busy && (
                      <Button type="button" variant="outline" size="sm" className="h-6 px-2 text-[10px] mt-1" onClick={() => handleRetry(i)}>
                        <RotateCcw className="h-3 w-3 mr-1" /> Reintentar este dedo
                      </Button>
                    )}
                  </div>
                );
              })}
              <p className="text-[10px] text-muted-foreground">
                Este reloj no envía un porcentaje de calidad. Solo guarda la huella si las 3 capturas coinciden, y si
                no, la rechaza. La prueba definitiva es que el trabajador cheque con ella.
              </p>
            </div>
          )}

          {notice && <div className="text-xs rounded border border-sky-500/30 bg-sky-500/10 text-sky-300 px-3 py-2">{notice}</div>}
        </div>

        <DialogFooter className="mt-4">
          <Button type="button" variant="ghost" size="sm" onClick={handleClose}>
            {steps.length > 0 && !busy ? 'Terminar' : 'Cerrar'}
          </Button>
          <Button
            type="button"
            size="sm"
            onClick={handleStart}
            disabled={busy || selectedFids.length === 0 || !deviceId}
            className="bg-emerald-600 hover:bg-emerald-500 text-white flex items-center gap-1.5"
          >
            <Fingerprint className="h-4 w-4" />
            {busy ? 'Enrolando…' : selectedFids.length > 1 ? `Enrolar ${selectedFids.length} dedos` : 'Enrolar dedo'}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
};
