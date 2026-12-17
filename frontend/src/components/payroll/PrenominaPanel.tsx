import React, { useCallback, useEffect, useState } from 'react';
import { AlertTriangle, CheckCircle2, Download, FileJson, Printer, RefreshCw, Send, ShieldCheck } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import {
  ACK_LABEL,
  captureAcuse,
  downloadAcuses,
  downloadVersionJson,
  getAcuses,
  getDeliveries,
  getValidation,
  getVersions,
  resend,
  type AckStatus,
  type Acuse,
  type Delivery,
  type PeriodValidation,
  type PeriodVersion,
} from '@/api/prenomina';
import { ReclamacionesPanel } from './ReclamacionesPanel';

interface Props {
  periodId: string;
  status: string;
  fechaInicio: string;
  fechaFin: string;
  reclamacionesHasta?: string | null;
  refreshKey?: unknown;
  onNotify: (text: string, type: 'success' | 'error') => void;
  onChanged?: () => void;
}

const deliveryColor: Record<string, string> = {
  enviado: 'bg-emerald-500/15 text-emerald-400 border-emerald-500/30',
  pendiente: 'bg-slate-500/15 text-slate-300 border-slate-500/30',
  reintentando: 'bg-amber-500/15 text-amber-400 border-amber-500/30',
  error: 'bg-rose-500/15 text-rose-400 border-rose-500/30',
};

const ackColor: Record<AckStatus, string> = {
  pendiente: 'text-slate-300',
  firmado_conforme: 'text-emerald-400',
  firmado_con_observaciones: 'text-amber-400',
  se_nego_a_firmar: 'text-rose-400',
};

export const PrenominaPanel: React.FC<Props> = ({ periodId, status, fechaInicio, fechaFin, reclamacionesHasta, refreshKey, onNotify, onChanged }) => {
  const [validation, setValidation] = useState<PeriodValidation | null>(null);
  const [versions, setVersions] = useState<PeriodVersion[]>([]);
  const [deliveries, setDeliveries] = useState<Delivery[]>([]);
  const [acuses, setAcuses] = useState<{ version: number; vigente: boolean; resumen: Record<AckStatus, number>; acuses: Acuse[] } | null>(null);
  const [draft, setDraft] = useState<Record<string, { status: AckStatus; obs: string }>>({});

  const load = useCallback(async () => {
    try {
      const [v, vs] = await Promise.all([getValidation(periodId), getVersions(periodId)]);
      setValidation(v);
      setVersions(vs);
      if (vs.length > 0) {
        const [d, a] = await Promise.all([getDeliveries(periodId), getAcuses(periodId)]);
        setDeliveries(d);
        setAcuses(a);
      } else {
        setDeliveries([]);
        setAcuses(null);
      }
    } catch (e: any) {
      onNotify(e.message, 'error');
    }
  }, [periodId, onNotify]);

  useEffect(() => {
    load();
  }, [load, status, refreshKey]);

  const saveAck = async (a: Acuse) => {
    const d = draft[a.pin];
    if (!d) return;
    try {
      const r = await captureAcuse(periodId, a.pin, d.status, d.obs || undefined) as { reclamacion?: string | null };
      onNotify(`Acuse ${a.folio} registrado: ${ACK_LABEL[d.status]}.` +
        (r?.reclamacion ? ` Las observaciones quedaron como reclamación ${r.reclamacion}: resuélvala antes del cierre.` : ''), 'success');
      onChanged?.();
      setDraft(prev => {
        const n = { ...prev };
        delete n[a.pin];
        return n;
      });
      load();
    } catch (e: any) {
      onNotify(e.message, 'error');
    }
  };

  const current = versions[versions.length - 1];
  const vigentes = deliveries.filter(d => current && d.version === current.version);

  return (
    <div className="rounded-xl border border-border/80 bg-card/60 p-4 space-y-4">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2 text-sm font-semibold">
          <ShieldCheck className="h-4 w-4 text-primary" /> Pre-nómina semanal y registro de jornada
        </div>
        <Button variant="ghost" size="sm" className="h-7 text-xs" onClick={load}>
          <RefreshCw className="h-3.5 w-3.5 mr-1" /> Actualizar
        </Button>
      </div>

      {validation && !validation.flujo_activo && status === 'abierto' && (
        <div className="rounded-lg border border-slate-500/40 bg-slate-500/5 p-3 text-xs text-slate-300">
          El flujo de publicación y envío a nómina está desactivado. Los tiempos cuentan para nómina desde la semana del{' '}
          <b>{new Date(`${validation.registro_inicio}T00:00:00`).toLocaleDateString('es-MX', { dateStyle: 'long' })}</b>; se activa en
          Cumplimiento → Integración con nómina. Mientras tanto puede revisar y corregir la semana.
        </div>
      )}

      {/* Validación previa */}
      {validation && (status === 'abierto' || status === 'publicado') && (validation.pendientes.length > 0 || status === 'abierto') && (
        <div className={`rounded-lg border p-3 text-xs space-y-2 ${validation.pendientes.length ? 'border-rose-500/40 bg-rose-500/5' : 'border-emerald-500/30 bg-emerald-500/5'}`}>
          {validation.pendientes.length === 0 ? (
            <div className="flex items-center gap-1.5 text-emerald-400 font-semibold">
              <CheckCircle2 className="h-3.5 w-3.5" /> Sin pendientes: la semana puede publicarse. Al publicar se recalcula, se congela
              una versión con huella SHA-256, se envía a nómina para que el trabajador la vea (aún no se paga) y se imprimen los acuses para firma.
            </div>
          ) : (
            <>
              <div className="flex items-center gap-1.5 text-rose-400 font-semibold">
                <AlertTriangle className="h-3.5 w-3.5" /> {validation.pendientes.length} pendiente(s) impiden {status === 'abierto' ? 'publicar' : 'el cierre'}:
              </div>
              <ul className="space-y-0.5 max-h-40 overflow-y-auto">
                {validation.pendientes.map((p, i) => (
                  <li key={i} className="font-mono">
                    {p.fecha} · {p.pin ?? '—'} · <span className="font-sans">{p.mensaje}</span>
                  </li>
                ))}
              </ul>
            </>
          )}
          {(validation.avisos || []).length > 0 && (
            <details>
              <summary className="cursor-pointer text-amber-400">{validation.avisos!.length} aviso(s) a revisar</summary>
              <ul className="mt-1 space-y-0.5">
                {validation.avisos!.map((p, i) => (
                  <li key={i}>{p.pin} · {p.mensaje}</li>
                ))}
              </ul>
            </details>
          )}
          {validation.alertas_legales.length > 0 && (
            <details>
              <summary className="cursor-pointer text-amber-400">{validation.alertas_legales.length} alerta(s) legales de la semana</summary>
              <ul className="mt-1 space-y-0.5">
                {validation.alertas_legales.map((a, i) => (
                  <li key={i}>{a.fecha} · {a.pin} · {a.alerta}</li>
                ))}
              </ul>
            </details>
          )}
        </div>
      )}

      {/* Versiones */}
      {versions.length > 0 && (
        <div className="space-y-1">
          <div className="text-xs font-semibold text-muted-foreground">Versiones congeladas (inmutables)</div>
          <table className="w-full text-xs">
            <thead className="text-muted-foreground">
              <tr><th className="text-left">Versión</th><th className="text-left">Huella SHA-256</th><th className="text-right">Empleados</th><th className="text-left pl-3">Cerrada por</th><th className="text-right">JSON</th></tr>
            </thead>
            <tbody>
              {versions.map(v => (
                <tr key={v.version} className="border-t border-border/50">
                  <td className="py-1">v{v.version}{v === current ? ' (vigente)' : ''}</td>
                  <td className="font-mono text-[10px]" title={v.sha256}>{v.sha256.slice(0, 24)}…</td>
                  <td className="text-right">{v.empleados}</td>
                  <td className="pl-3">{v.creado_por} · {new Date(v.creado_en).toLocaleString('es-MX', { timeZone: 'America/Mexico_City' })}</td>
                  <td className="text-right whitespace-nowrap">
                    <button className="text-primary hover:underline mr-2" onClick={() => downloadVersionJson(periodId, 'prenomina.tiempos', v.version).catch(e => onNotify(e.message, 'error'))}>
                      <FileJson className="inline h-3 w-3" /> tiempos
                    </button>
                    <button className="text-primary hover:underline" onClick={() => downloadVersionJson(periodId, 'prenomina.incidencias', v.version).catch(e => onNotify(e.message, 'error'))}>
                      <FileJson className="inline h-3 w-3" /> incidencias
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {/* Reclamaciones */}
      {status !== 'abierto' && (
        <ReclamacionesPanel
          periodId={periodId} status={status} reclamacionesHasta={reclamacionesHasta} fechaInicio={fechaInicio} fechaFin={fechaFin}
          trabajadores={(acuses?.acuses ?? []).map(a => ({ pin: a.pin, nombre: a.nombre }))}
          refreshKey={refreshKey} onNotify={onNotify} onChanged={onChanged}
        />
      )}

      {/* Entregas */}
      {versions.length > 0 && (
        <div className="space-y-1">
          <div className="flex items-center justify-between">
            <div className="text-xs font-semibold text-muted-foreground">Envíos al sistema de nómina (webhook)</div>
            {status !== 'abierto' && (
              <Button variant="outline" size="sm" className="h-7 text-xs" onClick={() => resend(periodId).then(r => { onNotify(`${r.encoladas} envío(s) en cola.`, 'success'); setTimeout(load, 2500); }).catch(e => onNotify(e.message, 'error'))}>
                <Send className="h-3.5 w-3.5 mr-1" /> Enviar / reintentar
              </Button>
            )}
          </div>
          {vigentes.length === 0 ? (
            <div className="text-xs text-muted-foreground">Sin destinos configurados. Configúrelos en Cumplimiento → Integración con nómina.</div>
          ) : (
            <table className="w-full text-xs">
              <thead className="text-muted-foreground">
                <tr><th className="text-left">Destino</th><th className="text-left">Evento</th><th className="text-left">Estado</th><th className="text-right">Intentos</th><th className="text-left pl-3">Detalle</th></tr>
              </thead>
              <tbody>
                {deliveries.map(d => (
                  <tr key={d.id} className={`border-t border-border/50 ${current && d.version !== current.version ? 'opacity-50' : ''}`}>
                    <td className="py-1">{d.destino} · v{d.version}</td>
                    <td className="font-mono">{d.evento}</td>
                    <td><Badge variant="outline" className={`text-[10px] ${deliveryColor[d.estatus] || ''}`}>{d.estatus}</Badge></td>
                    <td className="text-right">{d.intentos}</td>
                    <td className="pl-3 text-muted-foreground">
                      {d.entregado_en ? `Entregado ${new Date(d.entregado_en).toLocaleString('es-MX', { timeZone: 'America/Mexico_City' })}` : d.error || (d.siguiente_intento ? `Siguiente intento ${new Date(d.siguiente_intento).toLocaleTimeString('es-MX')}` : '')}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      )}

      {/* Acuses */}
      {acuses && (
        <div className="space-y-2">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="text-xs font-semibold text-muted-foreground">
              Acuses impresos v{acuses.version} —{' '}
              {(Object.keys(acuses.resumen) as AckStatus[]).map(k => (
                <span key={k} className={`mr-2 ${ackColor[k]}`}>{ACK_LABEL[k]}: {acuses.resumen[k]}</span>
              ))}
            </div>
            <Button size="sm" className="h-7 text-xs" onClick={() => downloadAcuses(periodId).catch(e => onNotify(e.message, 'error'))}>
              <Printer className="h-3.5 w-3.5 mr-1" /> Imprimir todos los acuses
            </Button>
          </div>
          <div className="max-h-80 overflow-y-auto">
            <table className="w-full text-xs">
              <thead className="text-muted-foreground sticky top-0 bg-card">
                <tr><th className="text-left">Trabajador</th><th className="text-left">Folio</th><th className="text-left">Estado</th><th className="text-left">Capturar resultado</th><th></th></tr>
              </thead>
              <tbody>
                {acuses.acuses.map(a => {
                  const d = draft[a.pin];
                  return (
                    <tr key={a.pin} className="border-t border-border/50 align-top">
                      <td className="py-1">{a.pin} · {a.nombre}</td>
                      <td className="font-mono">{a.folio}</td>
                      <td className={ackColor[a.estatus]}>
                        {ACK_LABEL[a.estatus]}
                        {a.observaciones && <div className="text-[10px] text-muted-foreground italic">“{a.observaciones}”</div>}
                      </td>
                      <td>
                        {acuses.vigente && (
                          <div className="flex flex-col gap-1">
                            <select
                              className="h-7 rounded border border-border bg-background px-1 text-xs"
                              value={d?.status ?? a.estatus}
                              onChange={e => setDraft(p => ({ ...p, [a.pin]: { status: e.target.value as AckStatus, obs: p[a.pin]?.obs ?? a.observaciones ?? '' } }))}
                            >
                              {(Object.keys(ACK_LABEL) as AckStatus[]).map(k => <option key={k} value={k}>{ACK_LABEL[k]}</option>)}
                            </select>
                            {d?.status === 'firmado_con_observaciones' && (
                              <input
                                className="h-7 rounded border border-border bg-background px-1 text-xs"
                                placeholder="Observaciones escritas por el trabajador"
                                value={d.obs}
                                onChange={e => setDraft(p => ({ ...p, [a.pin]: { ...p[a.pin], obs: e.target.value } }))}
                              />
                            )}
                          </div>
                        )}
                      </td>
                      <td className="text-right whitespace-nowrap">
                        {d && <Button size="sm" className="h-7 text-xs mr-1" onClick={() => saveAck(a)}>Guardar</Button>}
                        <Button variant="ghost" size="sm" className="h-7 text-xs" title="Imprimir acuse" onClick={() => downloadAcuses(periodId, [a.pin], acuses.version).catch(e => onNotify(e.message, 'error'))}>
                          <Download className="h-3.5 w-3.5" />
                        </Button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          {!acuses.vigente && <div className="text-[11px] text-amber-400">Esta versión fue reemplazada; capture los acuses de la versión vigente.</div>}
        </div>
      )}
    </div>
  );
};
