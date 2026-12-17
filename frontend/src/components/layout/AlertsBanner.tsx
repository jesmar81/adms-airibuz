import React, { useEffect, useState } from 'react';
import { AlertTriangle, CheckCircle2, ChevronDown, ChevronUp } from 'lucide-react';
import { getAlertas, type SystemAlert } from '@/api/alertas';

const hora = (s: string) => new Date(s).toLocaleString('es-MX', { timeZone: 'America/Mexico_City', dateStyle: 'short', timeStyle: 'short' });

/** Avisos operativos (reloj desconectado, respaldo, envíos a nómina). Se revisa cada minuto. */
export const AlertsBanner: React.FC = () => {
  const [alertas, setAlertas] = useState<SystemAlert[]>([]);
  const [open, setOpen] = useState(false);

  useEffect(() => {
    let alive = true;
    const load = () => getAlertas().then(r => alive && setAlertas(r.alertas)).catch(() => {});
    load();
    const t = window.setInterval(load, 60_000);
    return () => { alive = false; window.clearInterval(t); };
  }, []);

  const abiertas = alertas.filter(a => !a.cerrada_at);
  const resueltas = alertas.filter(a => a.cerrada_at);
  if (!abiertas.length && !resueltas.length) return null;

  if (!abiertas.length) {
    return (
      <div className="flex items-center gap-2 border-b border-emerald-500/20 bg-emerald-500/10 px-4 py-1.5 text-xs text-emerald-300">
        <CheckCircle2 className="h-3.5 w-3.5" />
        Resuelto: {resueltas[0].titulo} ({hora(resueltas[0].cerrada_at!)})
      </div>
    );
  }
  return (
    <div className="border-b border-red-500/30 bg-red-500/10 px-4 py-2 text-xs text-red-200">
      <button className="flex w-full items-center gap-2 text-left font-semibold" onClick={() => setOpen(o => !o)}>
        <AlertTriangle className="h-4 w-4 shrink-0 text-red-400" />
        <span className="flex-1">
          {abiertas.length === 1 ? abiertas[0].titulo : `${abiertas.length} avisos: ${abiertas.map(a => a.titulo).join(' · ')}`}
        </span>
        {open ? <ChevronUp className="h-3.5 w-3.5" /> : <ChevronDown className="h-3.5 w-3.5" />}
      </button>
      {open && (
        <ul className="mt-2 space-y-1.5 pl-6">
          {abiertas.map(a => (
            <li key={a.id}>
              <b>{a.titulo}</b> <span className="text-red-300/70">desde {hora(a.abierta_at)}</span>
              {a.detalle && <div className="text-red-200/80">{a.detalle}</div>}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
};
