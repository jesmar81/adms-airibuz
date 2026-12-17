import React, { useEffect, useRef, useState } from 'react';
import { History, Loader2 } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { recoverPunches, recoverPunchesStatus, type RecoverStatus } from '@/api/devices';
import { fechaMx, fechaMxMasDias } from '@/lib/utils';
import type { Device } from '@/types';

/** Pide al reloj las checadas de un rango y muestra en vivo cuántas llegaron. */
export const RecoverPunchesButton: React.FC<{ device: Device }> = ({ device }) => {
  const [open, setOpen] = useState(false);
  const [desde, setDesde] = useState(fechaMxMasDias(-7));
  const [hasta, setHasta] = useState(fechaMx());
  const [busy, setBusy] = useState(false);
  const [estado, setEstado] = useState<RecoverStatus | null>(null);
  const [error, setError] = useState<string | null>(null);
  const timer = useRef<number | null>(null);

  useEffect(() => () => { if (timer.current) window.clearInterval(timer.current); }, []);

  const iniciar = async () => {
    setError(null); setEstado(null); setBusy(true);
    try {
      const r = await recoverPunches(device.id, desde, hasta);
      let vueltas = 0;
      const tick = async () => {
        vueltas += 1;
        try {
          const s = await recoverPunchesStatus(device.id, desde, hasta, r.pedido_at);
          setEstado(s);
          if ((s.ordenes > 0 && s.contestadas >= s.ordenes && vueltas > 3) || vueltas > 36) {
            if (timer.current) window.clearInterval(timer.current);
            setBusy(false);
          }
        } catch { /* se reintenta en la siguiente vuelta */ }
      };
      timer.current = window.setInterval(tick, 5000);
      tick();
    } catch (e: any) {
      setError(typeof e?.data?.detail === 'string' ? e.data.detail : e.message);
      setBusy(false);
    }
  };

  if (!open) {
    return (
      <Button size="sm" variant="outline" onClick={() => setOpen(true)}
        className="h-8 text-xs" title="Pedir al reloj las checadas guardadas en su memoria (no duplica)">
        <History className="h-3.5 w-3.5 mr-1" /> Recuperar checadas
      </Button>
    );
  }
  return (
    <div className="w-full rounded-lg border border-border/70 bg-background/60 p-2.5 text-xs space-y-2">
      <div className="font-semibold">Recuperar checadas de la memoria del reloj</div>
      <div className="flex flex-wrap items-end gap-2">
        <label>Desde<br /><input type="date" value={desde} max={hasta} onChange={e => setDesde(e.target.value)} className="rounded border border-border bg-background px-2 py-1" /></label>
        <label>Hasta<br /><input type="date" value={hasta} max={fechaMx()} onChange={e => setHasta(e.target.value)} className="rounded border border-border bg-background px-2 py-1" /></label>
        <Button size="sm" className="h-7" disabled={busy} onClick={iniciar}>
          {busy ? <Loader2 className="h-3.5 w-3.5 mr-1 animate-spin" /> : null}{busy ? 'Recuperando…' : 'Recuperar'}
        </Button>
        <Button size="sm" variant="ghost" className="h-7" onClick={() => { setOpen(false); setEstado(null); setError(null); }}>Cerrar</Button>
      </div>
      {estado && (
        <div className="text-muted-foreground">
          El reloj contestó {estado.contestadas} de {estado.ordenes} solicitudes. Checadas del rango en el sistema: <b className="text-foreground">{estado.checadas_en_rango}</b>
          {' '}· nuevas recuperadas: <b className={estado.nuevas ? 'text-emerald-400' : 'text-foreground'}>{estado.nuevas}</b>
          {!busy && estado.ordenes > 0 && estado.contestadas < estado.ordenes && ' · el reloj no ha contestado todo: revisa que esté conectado.'}
        </div>
      )}
      {error && <div className="text-rose-400">{error}</div>}
      <div className="text-[10px] text-muted-foreground">Las checadas que ya estaban no se duplican. Cada noche el sistema pide solo las de los dos días anteriores.</div>
    </div>
  );
};
