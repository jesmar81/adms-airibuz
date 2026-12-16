import React, { useCallback, useEffect, useState } from 'react';
import { Check, ClipboardCheck, X } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { approveAdjustment, listAdjustments, rejectAdjustment, TIPOS_CHECADA, type Adjustment } from '@/api/live';

const ACCION: Record<string, string> = { agregar: 'Agregar checada', editar: 'Definir/corregir checada', desactivar: 'Anular checada' };

/** Solicitudes de ajuste pendientes. Las aprueba otra persona (admin); al aprobar se recalcula el día. */
export const AdjustmentsPanel: React.FC<{ refreshKey?: number; onChanged?: (msg: string) => void }> = ({ refreshKey, onChanged }) => {
  const [items, setItems] = useState<Adjustment[]>([]);
  const [rechazo, setRechazo] = useState<{ id: string; motivo: string } | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      setItems(await listAdjustments('pendiente'));
    } catch {
      /* sin permisos o sin conexión: se reintenta */
    }
  }, []);

  useEffect(() => {
    load();
  }, [load, refreshKey]);

  const run = async (fn: () => Promise<unknown>, msg: string) => {
    setErr(null);
    try {
      await fn();
      setRechazo(null);
      onChanged?.(msg);
      load();
    } catch (e: any) {
      setErr(e?.data?.detail ? String(e.data.detail) : e.message);
    }
  };

  if (items.length === 0) return null;
  const tipo = (n: number) => TIPOS_CHECADA.find(t => t.value === n)?.label ?? `Tipo ${n}`;

  return (
    <div className="rounded-xl border border-amber-500/30 bg-card p-4 space-y-2">
      <h2 className="text-sm font-semibold flex items-center gap-1.5">
        <ClipboardCheck className="h-4 w-4 text-amber-400" /> Ajustes por aprobar ({items.length})
      </h2>
      <p className="text-[11px] text-muted-foreground">
        La checada original nunca se modifica. Al aprobar, la corrección se aplica al cálculo del día. Quien solicita no puede aprobar su propia solicitud.
      </p>
      {err && <p className="text-xs text-rose-300">{err}</p>}
      <div className="divide-y divide-border/60 rounded-lg border border-border/70">
        {items.map(a => {
          const f = new Date(a.fecha_hora_ajuste);
          return (
            <div key={a.id} className="p-2.5 text-xs space-y-1.5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span>
                  <strong>PIN {a.pin}</strong> · {ACCION[a.tipo_ajuste] ?? a.tipo_ajuste}:{' '}
                  <span className="font-mono">
                    {f.toLocaleDateString('es-MX', { timeZone: 'America/Mexico_City' })} {f.toLocaleTimeString('es-MX', { hour: '2-digit', minute: '2-digit', timeZone: 'America/Mexico_City' })}
                  </span>{' '}
                  como <strong>{tipo(a.sentido)}</strong>
                  {a.con_goce_sueldo && (
                    <span className="ml-1 rounded border border-emerald-500/40 px-1 text-[10px] text-emerald-300">resto del día: permiso con goce</span>
                  )}
                </span>
                <span className="flex gap-1.5">
                  <Button size="sm" className="h-6 px-2 text-[10px] bg-emerald-600 hover:bg-emerald-500 text-white"
                    onClick={() => run(() => approveAdjustment(a.id), 'Ajuste aprobado y día recalculado.')}>
                    <Check className="h-3 w-3 mr-1" /> Aprobar
                  </Button>
                  <Button size="sm" variant="outline" className="h-6 px-2 text-[10px]" onClick={() => setRechazo({ id: a.id, motivo: '' })}>
                    <X className="h-3 w-3 mr-1" /> Rechazar
                  </Button>
                </span>
              </div>
              <p className="text-muted-foreground">Motivo: {a.motivo}</p>
              {rechazo?.id === a.id && (
                <div className="flex gap-2">
                  <input
                    value={rechazo.motivo}
                    onChange={e => setRechazo({ id: a.id, motivo: e.target.value })}
                    placeholder="Motivo del rechazo (mínimo 10 caracteres)"
                    className="h-7 flex-1 rounded border border-input bg-card px-2"
                  />
                  <Button size="sm" variant="destructive" className="h-7 px-2 text-[10px]" disabled={rechazo.motivo.trim().length < 10}
                    onClick={() => run(() => rejectAdjustment(a.id, rechazo.motivo.trim()), 'Ajuste rechazado.')}>
                    Confirmar rechazo
                  </Button>
                </div>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
};
