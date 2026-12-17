import React, { useCallback, useEffect, useState } from 'react';
import { MessageSquareWarning, Plus } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import {
  ORIGEN_LABEL,
  TIPO_RECLAMACION,
  createCorreccion,
  listCorrecciones,
  resolveCorreccion,
  type Correccion,
} from '@/api/prenomina';

interface Props {
  periodId: string;
  status: string;
  reclamacionesHasta?: string | null;
  fechaInicio: string;
  fechaFin: string;
  trabajadores: { pin: string; nombre?: string | null }[];
  refreshKey?: unknown;
  onNotify: (text: string, type: 'success' | 'error') => void;
  onChanged?: () => void;
}

const estatusColor: Record<string, string> = {
  pendiente: 'bg-amber-500/15 text-amber-400 border-amber-500/30',
  aprobada: 'bg-emerald-500/15 text-emerald-400 border-emerald-500/30',
  rechazada: 'bg-rose-500/15 text-rose-400 border-rose-500/30',
};

const fmt = (iso?: string | null) =>
  iso ? new Date(iso).toLocaleString('es-MX', { timeZone: 'America/Mexico_City', dateStyle: 'short', timeStyle: 'short' }) : '';

export const ReclamacionesPanel: React.FC<Props> = ({
  periodId, status, reclamacionesHasta, fechaInicio, fechaFin, trabajadores, refreshKey, onNotify, onChanged,
}) => {
  const [items, setItems] = useState<Correccion[]>([]);
  const [draft, setDraft] = useState<Record<string, { estatus: 'aprobada' | 'rechazada'; comentario: string }>>({});
  const [nueva, setNueva] = useState<{ pin: string; tipo: string; fecha: string; motivo: string } | null>(null);
  const [saving, setSaving] = useState(false);

  const load = useCallback(async () => {
    try {
      setItems(await listCorrecciones(periodId));
    } catch (e: any) {
      onNotify(e.message, 'error');
    }
  }, [periodId, onNotify]);

  useEffect(() => { load(); }, [load, refreshKey]);

  const enPlazo = status === 'publicado' && (!reclamacionesHasta || new Date(reclamacionesHasta) > new Date());
  const pendientes = items.filter(i => i.estatus === 'pendiente').length;

  const resolver = async (c: Correccion) => {
    const d = draft[c.id];
    if (!d || d.comentario.trim().length < 5) {
      onNotify('Escriba la respuesta para el trabajador (mínimo 5 caracteres).', 'error');
      return;
    }
    setSaving(true);
    try {
      await resolveCorreccion(c.id, d.estatus, d.comentario.trim());
      onNotify(`Reclamación ${c.folio} ${d.estatus}.`, 'success');
      setDraft(p => { const n = { ...p }; delete n[c.id]; return n; });
      await load();
      onChanged?.();
    } catch (e: any) {
      onNotify(e.message, 'error');
    } finally {
      setSaving(false);
    }
  };

  const registrar = async () => {
    if (!nueva || !nueva.pin || nueva.motivo.trim().length < 5) {
      onNotify('Elija al trabajador y escriba lo que reclama.', 'error');
      return;
    }
    setSaving(true);
    try {
      const c = await createCorreccion(periodId, {
        pin: nueva.pin, tipo: nueva.tipo, motivo: nueva.motivo.trim(), fecha: nueva.fecha || null,
      });
      onNotify(`Reclamación registrada con folio ${c.folio}.`, 'success');
      setNueva(null);
      await load();
      onChanged?.();
    } catch (e: any) {
      onNotify(e.message, 'error');
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="space-y-2">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-1.5 text-xs font-semibold text-muted-foreground">
          <MessageSquareWarning className="h-3.5 w-3.5" />
          Reclamaciones de los trabajadores ({items.length}
          {pendientes > 0 && <span className="text-amber-400">, {pendientes} sin resolver</span>})
          {status === 'publicado' && reclamacionesHasta && (
            <span className="font-normal">
              · {enPlazo ? 'reciben hasta' : 'el plazo terminó el'} {fmt(new Date(new Date(reclamacionesHasta).getTime() - 60000).toISOString())}
            </span>
          )}
        </div>
        {enPlazo && !nueva && (
          <Button variant="outline" size="sm" className="h-7 text-xs" onClick={() => setNueva({ pin: '', tipo: 'otro', fecha: '', motivo: '' })}>
            <Plus className="h-3.5 w-3.5 mr-1" /> Registrar reclamación en persona
          </Button>
        )}
      </div>

      {nueva && (
        <div className="rounded-lg border border-border/70 p-2 grid gap-2 sm:grid-cols-[1.5fr_1fr_1fr] text-xs">
          <select className="h-8 rounded border border-border bg-background px-1" value={nueva.pin}
                  onChange={e => setNueva({ ...nueva, pin: e.target.value })}>
            <option value="">Trabajador…</option>
            {trabajadores.map(t => <option key={t.pin} value={t.pin}>{t.pin} · {t.nombre}</option>)}
          </select>
          <select className="h-8 rounded border border-border bg-background px-1" value={nueva.tipo}
                  onChange={e => setNueva({ ...nueva, tipo: e.target.value })}>
            {Object.entries(TIPO_RECLAMACION).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select>
          <input type="date" className="h-8 rounded border border-border bg-background px-1" min={fechaInicio} max={fechaFin}
                 value={nueva.fecha} onChange={e => setNueva({ ...nueva, fecha: e.target.value })} title="Día que reclama (opcional)" />
          <textarea className="sm:col-span-3 min-h-[56px] rounded border border-border bg-background p-1.5"
                    placeholder="Lo que reclama el trabajador, con sus palabras"
                    value={nueva.motivo} onChange={e => setNueva({ ...nueva, motivo: e.target.value })} />
          <div className="sm:col-span-3 flex justify-end gap-2">
            <Button variant="ghost" size="sm" className="h-7 text-xs" onClick={() => setNueva(null)}>Cancelar</Button>
            <Button size="sm" className="h-7 text-xs" disabled={saving} onClick={registrar}>Registrar</Button>
          </div>
        </div>
      )}

      {items.length === 0 ? (
        <div className="text-xs text-muted-foreground">
          {status === 'publicado' ? 'Sin reclamaciones.' : 'No hubo reclamaciones en esta semana.'}
        </div>
      ) : (
        <div className="max-h-96 overflow-y-auto">
          <table className="w-full text-xs">
            <thead className="text-muted-foreground sticky top-0 bg-card">
              <tr><th className="text-left">Folio</th><th className="text-left">Trabajador</th><th className="text-left">Reclama</th><th className="text-left">Estado / respuesta</th></tr>
            </thead>
            <tbody>
              {items.map(c => {
                const d = draft[c.id];
                return (
                  <tr key={c.id} className="border-t border-border/50 align-top">
                    <td className="py-1 font-mono whitespace-nowrap">
                      {c.folio}
                      <div className="font-sans text-[10px] text-muted-foreground">{ORIGEN_LABEL[c.origen]} · {fmt(c.solicitado_en)}</div>
                    </td>
                    <td>{c.pin} · {c.nombre}</td>
                    <td className="max-w-[320px]">
                      <div className="text-[10px] text-muted-foreground">
                        {TIPO_RECLAMACION[c.tipo] ?? c.tipo}{c.fecha ? ` · ${c.fecha}` : ''}
                        {c.hora_propuesta ? ` · propone ${c.hora_propuesta}${c.sentido_propuesto ? ` (${c.sentido_propuesto.replace('_', ' ')})` : ''}` : ''}
                      </div>
                      “{c.motivo}”
                    </td>
                    <td className="min-w-[240px]">
                      <Badge variant="outline" className={`text-[10px] ${estatusColor[c.estatus]}`}>{c.estatus}</Badge>
                      {c.estatus !== 'pendiente' ? (
                        <div className="text-[11px] mt-0.5">
                          “{c.comentario}”
                          <div className="text-[10px] text-muted-foreground">{c.resuelto_por} · {fmt(c.resuelto_en)}</div>
                        </div>
                      ) : status === 'publicado' && (
                        <div className="flex flex-col gap-1 mt-1">
                          <div className="flex gap-1">
                            {(['aprobada', 'rechazada'] as const).map(e => (
                              <Button key={e} size="sm" variant={d?.estatus === e ? 'default' : 'outline'} className="h-6 text-[11px] px-2"
                                      onClick={() => setDraft(p => ({ ...p, [c.id]: { estatus: e, comentario: p[c.id]?.comentario ?? '' } }))}>
                                {e === 'aprobada' ? 'Procede' : 'No procede'}
                              </Button>
                            ))}
                          </div>
                          {d && (
                            <>
                              <input className="h-7 rounded border border-border bg-background px-1"
                                     placeholder="Respuesta para el trabajador"
                                     value={d.comentario} onChange={ev => setDraft(p => ({ ...p, [c.id]: { ...d, comentario: ev.target.value } }))} />
                              {d.estatus === 'aprobada' && (
                                <div className="text-[10px] text-amber-400">
                                  Si cambia el tiempo, registre también el ajuste de la checada: entra en la versión final al cerrar.
                                </div>
                              )}
                              <Button size="sm" className="h-7 text-xs self-start" disabled={saving} onClick={() => resolver(c)}>Guardar respuesta</Button>
                            </>
                          )}
                        </div>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
};
