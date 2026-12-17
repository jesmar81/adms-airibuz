import React, { useCallback, useEffect, useState } from 'react';
import { fechaMx } from '@/lib/utils';
import {
  AlertTriangle, CalendarClock, CheckCircle2, Download, FileClock, Link2, Plug, Save, Scale, ShieldCheck, Stamp, Building2,
} from 'lucide-react';
import { Tabs, TabsList, TabsTrigger, TabsContent } from '@/components/ui/tabs';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import { Switch } from '@/components/ui/switch';
import { useAuth } from '@/context/AuthContext';
import {
  downloadRegistry, downloadSealToken, getIntegrityStatus, listSeals, sealNow, verifyIntegrity, verifyExport, sha256File, type ExportCheck,
  type IntegrityStatus, type Seal, type VerifyResult,
} from '@/api/integrity';
import {
  createWebhook, getCompany, type CompanyData, listConcepts, listWebhooks, putCompany, testWebhook, updateConcept, updateWebhook,
  type Concept, type WebhookEndpoint, type Flujo, getFlujo, putFlujo, putCorreccionesSecret, getEmpleadosSecretStatus, putEmpleadosSecret,
} from '@/api/prenomina';
import { DIAS, getWeekStart, putWeekStart } from '@/api/labor';
import { LaborCompliancePanel } from '@/components/shifts/LaborCompliancePanel';
import { PrivacyPanel } from '@/components/privacy/PrivacyPanel';

const EVENTOS = ['prenomina.tiempos', 'prenomina.incidencias', 'prenomina.cierre', 'correccion.resuelta'];
const card = 'rounded-xl border border-border/80 bg-card p-4 space-y-3';
const input = 'h-8 rounded border border-border bg-background px-2 text-xs';

const Msg: React.FC<{ m: { text: string; ok: boolean } | null }> = ({ m }) =>
  m ? <div className={`text-xs rounded border px-3 py-2 ${m.ok ? 'border-emerald-500/30 text-emerald-300 bg-emerald-500/10' : 'border-rose-500/40 text-rose-300 bg-rose-500/10'}`}>{m.text}</div> : null;

/* ------------------------------------------------------------------ Integridad */
const IntegrityTab: React.FC = () => {
  const { can } = useAuth();
  const [st, setSt] = useState<IntegrityStatus | null>(null);
  const [res, setRes] = useState<VerifyResult | null>(null);
  const [seals, setSeals] = useState<Seal[]>([]);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<{ text: string; ok: boolean } | null>(null);
  const today = fechaMx();
  const [desde, setDesde] = useState(today.slice(0, 8) + '01');
  const [hasta, setHasta] = useState(today);
  const [pin, setPin] = useState('');

  const load = useCallback(() => {
    getIntegrityStatus().then(setSt).catch(e => setMsg({ text: e.message, ok: false }));
    listSeals().then(s => setSeals([...s.sellos].reverse())).catch(() => {});
  }, []);
  useEffect(load, [load]);

  const verify = async () => {
    setBusy(true);
    try {
      setRes(await verifyIntegrity());
    } catch (e: any) {
      setMsg({ text: e.message, ok: false });
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-4">
      <div className={card}>
        <div className="flex items-center gap-2 text-sm font-semibold"><ShieldCheck className="h-4 w-4 text-primary" /> Bitácora encadenada (inmutabilidad)</div>
        <p className="text-xs text-muted-foreground">
          Cada checada y cada cambio en ajustes, turnos, incidencias, tiempo extra y periodos se registra en una cadena SHA-256: cada
          evento incluye la huella del anterior, de modo que alterar o borrar cualquier dato rompe la cadena. La base de datos
          impide modificar o borrar checadas originales; las correcciones son ajustes autorizados que conservan el original.
          Diariamente se sella la cabeza de la cadena con una Autoridad de Sellado de Tiempo (RFC 3161).
        </p>
        {st && (
          <div className="grid grid-cols-2 md:grid-cols-4 gap-2 text-xs">
            <div className="rounded-lg border border-border/60 p-2"><div className="text-muted-foreground">Eventos registrados</div><div className="font-mono text-lg font-bold">{st.ultimo_evento}</div></div>
            <div className="rounded-lg border border-border/60 p-2"><div className="text-muted-foreground">Sin sellar aún</div><div className="font-mono text-lg font-bold">{st.eventos_sin_sellar}</div></div>
            <div className="rounded-lg border border-border/60 p-2"><div className="text-muted-foreground">Sellos emitidos</div><div className="font-mono text-lg font-bold">{st.sellos_emitidos}</div></div>
            <div className="rounded-lg border border-border/60 p-2">
              <div className="text-muted-foreground">Último sello</div>
              <div className="font-mono text-xs">{st.ultimo_sello ? `${st.ultimo_sello.tsa_fecha ?? st.ultimo_sello.fecha} · ${st.ultimo_sello.status}` : '—'}</div>
              {st.ultimo_sello?.last_error && <div className="text-[10px] text-rose-400">{st.ultimo_sello.last_error}</div>}
            </div>
          </div>
        )}
        <div className="flex gap-2">
          <Button size="sm" onClick={verify} disabled={busy}><CheckCircle2 className="h-3.5 w-3.5 mr-1" />{busy ? 'Verificando…' : 'Verificar integridad completa'}</Button>
          {can('security', 'update') && (
            <Button size="sm" variant="outline" onClick={() => sealNow().then(r => { setMsg({ text: r.sello ? 'Sello solicitado a la TSA.' : r.mensaje || 'Sin cambios.', ok: true }); load(); }).catch(e => setMsg({ text: e.message, ok: false }))}>
              <Stamp className="h-3.5 w-3.5 mr-1" /> Sellar ahora
            </Button>
          )}
        </div>
        <Msg m={msg} />
        {res && (
          <div className={`rounded-lg border p-3 text-xs space-y-1 ${res.integra ? 'border-emerald-500/30 bg-emerald-500/5' : 'border-rose-500/40 bg-rose-500/10'}`}>
            <div className="font-semibold flex items-center gap-1.5">
              {res.integra ? <CheckCircle2 className="h-4 w-4 text-emerald-400" /> : <AlertTriangle className="h-4 w-4 text-rose-400" />}
              {res.integra ? 'Registro íntegro' : 'SE DETECTARON ALTERACIONES'} — {res.eventos_verificados} eventos verificados ({res.verificado_en})
            </div>
            <div className="font-mono text-[10px] break-all">Huella actual: {res.ultimo_hash}</div>
            {res.errores.map((e, i) => <div key={i} className="text-rose-300">[{e.codigo}] {e.mensaje}</div>)}
          </div>
        )}
      </div>

      <div className={card}>
        <div className="flex items-center gap-2 text-sm font-semibold"><FileClock className="h-4 w-4 text-primary" /> Registro de jornada para inspección (STPS)</div>
        <p className="text-xs text-muted-foreground">
          Datos del patrón y del trabajador (CURP, puesto), jornada diaria (horas ordinarias y extra, comida, descansos, incidencias),
          cada checada original con su evento en la bitácora y su sello de tiempo, y los ajustes autorizados. PDF, CSV y JSON llevan
          los mismos datos y el mismo <span className="font-mono">datos_sha256</span>; cada exportación queda registrada en la bitácora.
        </p>
        <div className="flex flex-wrap items-end gap-2 text-xs">
          <label>Desde<br /><input type="date" className={input} value={desde} onChange={e => setDesde(e.target.value)} /></label>
          <label>Hasta<br /><input type="date" className={input} value={hasta} onChange={e => setHasta(e.target.value)} /></label>
          <label>PIN (opcional)<br /><input className={`${input} w-28`} value={pin} onChange={e => setPin(e.target.value)} /></label>
          <Button size="sm" onClick={() => downloadRegistry(desde, hasta, pin || undefined, 'pdf').catch(e => setMsg({ text: e.message, ok: false }))}><Download className="h-3.5 w-3.5 mr-1" /> PDF</Button>
          <Button size="sm" variant="outline" onClick={() => downloadRegistry(desde, hasta, pin || undefined, 'csv').catch(e => setMsg({ text: e.message, ok: false }))}><Download className="h-3.5 w-3.5 mr-1" /> CSV</Button>
          <Button size="sm" variant="outline" onClick={() => downloadRegistry(desde, hasta, pin || undefined, 'json').catch(e => setMsg({ text: e.message, ok: false }))}><Download className="h-3.5 w-3.5 mr-1" /> JSON</Button>
        </div>
        <VerifyDocument />
      </div>

      <div className={card}>
        <div className="flex items-center gap-2 text-sm font-semibold"><Stamp className="h-4 w-4 text-primary" /> Sellos de tiempo RFC 3161</div>
        {seals.length === 0 ? <div className="text-xs text-muted-foreground">Aún no hay sellos.</div> : (
          <table className="w-full text-xs">
            <thead className="text-muted-foreground"><tr><th className="text-left">Fecha</th><th className="text-left">Eventos</th><th className="text-left">TSA</th><th className="text-left">Hora TSA</th><th className="text-left">Estado</th><th></th></tr></thead>
            <tbody>
              {seals.map(s => (
                <tr key={s.id} className="border-t border-border/50">
                  <td className="py-1">{s.fecha}</td>
                  <td className="font-mono" title={`Declaración: ${s.declaracion}\nDigest: ${s.digest}`}>{s.desde_seq}–{s.hasta_seq}</td>
                  <td>{s.tsa ?? '—'}</td>
                  <td className="font-mono">{s.tsa_fecha ?? '—'}</td>
                  <td>
                    {s.estatus !== 'sellado' ? <Badge variant="outline" className="text-[10px]">{s.estatus}</Badge>
                      : s.valido ? <span className="text-emerald-400">Válido</span>
                      : <span className="text-rose-400" title={s.errores.join('; ')}>Inválido</span>}
                  </td>
                  <td className="text-right">
                    {s.estatus === 'sellado' && can('attendance', 'export') && (
                      <button className="text-primary hover:underline" onClick={() => downloadSealToken(s.id)}>token .tsr</button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
        <p className="text-[11px] text-muted-foreground">
          Verificación independiente con OpenSSL: <code>openssl ts -verify -token_in -in sello.tsr -digest &lt;digest&gt; -CAfile cacert.pem -untrusted tsa.crt</code>
          (ver docs/registro-electronico-jornada.md).
        </p>
      </div>
    </div>
  );
};

/* ------------------------------------------------------------------ Flujo semanal de pre-nómina */
const FlowCard: React.FC = () => {
  const { user, can } = useAuth();
  const [f, setF] = useState<Flujo | null>(null);
  const [dias, setDias] = useState(2);
  const [hora, setHora] = useState('09:00');
  const [secreto, setSecreto] = useState('');
  const [secretoEmp, setSecretoEmp] = useState('');
  const [empConfig, setEmpConfig] = useState(false);
  const [msg, setMsg] = useState<{ text: string; ok: boolean } | null>(null);
  const isAdmin = user?.role === 'admin' || user?.role === 'superadmin' || !!(user as any)?.is_superadmin;
  const canEdit = can('payroll', 'update');

  const load = useCallback(() => {
    getFlujo().then(x => { setF(x); setDias(x.dias_reclamacion); setHora(x.hora_cierre); }).catch(e => setMsg({ text: e.message, ok: false }));
    getEmpleadosSecretStatus().then(x => setEmpConfig(x.configurado)).catch(() => {});
  }, []);
  useEffect(load, [load]);

  const err = (e: any) => setMsg({ text: typeof e?.data?.detail === 'string' ? e.data.detail : e.message, ok: false });
  const inicio = f ? new Date(`${f.registro_inicio}T00:00:00`).toLocaleDateString('es-MX', { dateStyle: 'long' }) : '';

  if (!f) return <div className={card}><Msg m={msg} /></div>;
  return (
    <div className={card}>
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-2 text-sm font-semibold"><CalendarClock className="h-4 w-4 text-primary" /> Flujo semanal de pre-nómina</div>
        <Badge variant="outline" className={f.activo ? 'bg-emerald-500/15 text-emerald-400 border-emerald-500/30' : 'bg-slate-500/15 text-slate-300 border-slate-500/30'}>
          {f.activo ? 'Activo' : 'Desactivado'}
        </Badge>
      </div>
      <ol className="text-xs text-muted-foreground list-decimal pl-5 space-y-0.5">
        <li>Terminada la semana, RRHH la <b>publica</b>: se envían tiempos e incidencias al portal de nómina para que cada trabajador los vea (todavía no se pagan) y se imprimen los acuses para firma.</li>
        <li>El trabajador tiene <b>{f.dias_reclamacion} días</b> para reclamar: en persona, anotándolo en el acuse o desde el portal.</li>
        <li>Al vencer el plazo, el sistema <b>cierra solo</b> el siguiente día hábil a las {f.hora_cierre} (si el miércoles es festivo, el jueves) y envía <code>prenomina.cierre</code>: hasta entonces la nómina no toma la semana.</li>
      </ol>
      <div className="text-xs">
        Los tiempos cuentan para nómina desde la semana del <b>{inicio}</b>.{' '}
        {f.activo
          ? <>Activado por {f.activado_por} el {f.activado_at ? new Date(f.activado_at).toLocaleString('es-MX', { timeZone: 'America/Mexico_City' }) : ''}.</>
          : f.puede_activar ? 'Ya puede activarse.' : <span className="text-amber-400">No puede activarse antes de esa fecha.</span>}
      </div>
      <div className="flex flex-wrap items-end gap-3 text-xs">
        <label className="flex items-center gap-2">
          Activo
          <Switch checked={f.activo} disabled={!isAdmin || (!f.activo && !f.puede_activar)}
            onCheckedChange={v => {
              if (!window.confirm(v ? '¿Activar el flujo? Desde ahora las semanas se publican y se cierran solas para enviarse a nómina.' : '¿Desactivar el flujo? Las semanas publicadas no se cerrarán solas.')) return;
              putFlujo({ activo: v }).then(x => { setF(x); setMsg({ text: v ? 'Flujo activado.' : 'Flujo desactivado.', ok: true }); }).catch(err);
            }} />
        </label>
        <label>Días para reclamar<br /><input type="number" min={1} max={7} className={`${input} w-20`} value={dias} disabled={!canEdit} onChange={e => setDias(Number(e.target.value))} /></label>
        <label>Hora del cierre automático<br /><input type="time" className={`${input} w-28`} value={hora} disabled={!canEdit} onChange={e => setHora(e.target.value)} /></label>
        {canEdit && (dias !== f.dias_reclamacion || hora !== f.hora_cierre) && (
          <Button size="sm" onClick={() => putFlujo({ dias_reclamacion: dias, hora_cierre: hora }).then(x => { setF(x); setMsg({ text: 'Plazos guardados.', ok: true }); }).catch(err)}>
            <Save className="h-3.5 w-3.5 mr-1" /> Guardar plazos
          </Button>
        )}
      </div>
      <div className="flex flex-wrap items-end gap-2 text-xs border-t border-border/60 pt-3">
        <label className="flex-1 min-w-[260px]">
          Secreto para las reclamaciones que envía Frappe ({f.tiene_secreto_correcciones ? 'configurado; escriba uno nuevo para cambiarlo' : 'sin configurar'})<br />
          <input type="password" className={`${input} w-full`} placeholder="Mínimo 16 caracteres; el mismo va en ADMS Settings → correcciones_secret"
            value={secreto} disabled={!isAdmin} onChange={e => setSecreto(e.target.value)} />
        </label>
        {isAdmin && secreto.length >= 16 && (
          <Button size="sm" onClick={() => putCorreccionesSecret(secreto).then(() => { setSecreto(''); load(); setMsg({ text: 'Secreto de reclamaciones guardado.', ok: true }); }).catch(err)}>Guardar secreto</Button>
        )}
      </div>
      <div className="flex flex-wrap items-end gap-2 text-xs">
        <label className="flex-1 min-w-[260px]">
          Secreto para los trabajadores que envía Frappe ({empConfig ? 'configurado; escriba uno nuevo para cambiarlo' : 'sin configurar'})<br />
          <input type="password" className={`${input} w-full`} placeholder="Mínimo 16 caracteres; distinto a los otros dos; el mismo va en ADMS Settings de Frappe"
            value={secretoEmp} disabled={!isAdmin} onChange={e => setSecretoEmp(e.target.value)} />
        </label>
        {isAdmin && secretoEmp.length >= 16 && (
          <Button size="sm" onClick={() => putEmpleadosSecret(secretoEmp).then(() => { setSecretoEmp(''); load(); setMsg({ text: 'Secreto de trabajadores guardado.', ok: true }); }).catch(err)}>Guardar secreto</Button>
        )}
      </div>
      <Msg m={msg} />
    </div>
  );
};

/* ------------------------------------------------------------------ Integración con nómina */
const emptyWh = { nombre: '', url: '', secreto: '', cabeceras: '', eventos: EVENTOS, activo: true };

const IntegrationTab: React.FC = () => {
  const { can } = useAuth();
  const [eps, setEps] = useState<WebhookEndpoint[]>([]);
  const [concepts, setConcepts] = useState<Concept[]>([]);
  const [edit, setEdit] = useState<string | null>(null);
  const [form, setForm] = useState({ ...emptyWh });
  const [msg, setMsg] = useState<{ text: string; ok: boolean } | null>(null);
  const [keys, setKeys] = useState<Record<string, string>>({});

  const load = useCallback(() => {
    listWebhooks().then(setEps).catch(e => setMsg({ text: e.message, ok: false }));
    listConcepts().then(c => { setConcepts(c); setKeys(Object.fromEntries(c.map(x => [x.codigo, x.clave_externa ?? '']))); }).catch(() => {});
  }, []);
  useEffect(load, [load]);

  const save = async () => {
    let cabeceras: Record<string, string> | null = null;
    if (form.cabeceras.trim()) {
      try {
        cabeceras = JSON.parse(form.cabeceras);
      } catch {
        setMsg({ text: 'Las cabeceras deben ser JSON, p. ej. {"Authorization": "token api_key:api_secret"}', ok: false });
        return;
      }
    }
    const body = { nombre: form.nombre, url: form.url, secreto: form.secreto || undefined, cabeceras: edit && !form.cabeceras.trim() ? undefined : cabeceras, eventos: form.eventos, activo: form.activo };
    try {
      if (edit && edit !== 'new') await updateWebhook(edit, body as any);
      else await createWebhook(body as any);
      setMsg({ text: 'Destino guardado.', ok: true });
      setEdit(null);
      setForm({ ...emptyWh });
      load();
    } catch (e: any) {
      setMsg({ text: typeof e?.data?.detail === 'string' ? e.data.detail : e.message, ok: false });
    }
  };

  const canEdit = can('security', 'update');

  return (
    <div className="space-y-4">
      <FlowCard />
      <div className={card}>
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2 text-sm font-semibold"><Plug className="h-4 w-4 text-primary" /> Destinos webhook (sistema de nómina Frappe)</div>
          {canEdit && edit === null && <Button size="sm" onClick={() => { setEdit('new'); setForm({ ...emptyWh }); }}>Agregar destino</Button>}
        </div>
        <p className="text-xs text-muted-foreground">
          POST JSON firmados con HMAC-SHA256. Al <b>publicar</b> (y en cada versión corregida): <code>prenomina.tiempos</code> (detalle para el
          trabajador) y <code>prenomina.incidencias</code> (lo único que se descuenta o se paga), con <code>reemplaza_version</code>. Al
          <b>cerrar</b>: <code>prenomina.cierre</code> (versión y documento_sha256 definitivos; desde ahí la nómina la toma). Al resolver una
          reclamación hecha en el portal: <code>correccion.resuelta</code>. Guía del receptor: docs/PROMPT_FRAPPE.md.
        </p>
        <table className="w-full text-xs">
          <thead className="text-muted-foreground"><tr><th className="text-left">Nombre</th><th className="text-left">URL</th><th className="text-left">Eventos</th><th className="text-left">Activo</th><th></th></tr></thead>
          <tbody>
            {eps.map(e => (
              <tr key={e.id} className="border-t border-border/50">
                <td className="py-1">{e.nombre}</td>
                <td className="font-mono">{e.url}</td>
                <td>{e.eventos.join(', ')}</td>
                <td>{e.activo ? 'Sí' : 'No'}</td>
                <td className="text-right whitespace-nowrap">
                  {canEdit && <button className="text-primary hover:underline mr-3" onClick={() => testWebhook(e.id).then(r => setMsg({ text: r.ok ? `Ping OK (HTTP ${r.http}).` : `Ping falló: ${r.http ?? ''} ${r.respuesta}`, ok: r.ok }))}>Probar</button>}
                  {canEdit && <button className="text-primary hover:underline" onClick={() => { setEdit(e.id); setForm({ nombre: e.nombre, url: e.url, secreto: '', cabeceras: '', eventos: e.eventos, activo: e.activo }); }}>Editar</button>}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        {edit !== null && (
          <div className="rounded-lg border border-border p-3 grid grid-cols-1 md:grid-cols-2 gap-2 text-xs">
            <label>Nombre<br /><input className={`${input} w-full`} value={form.nombre} onChange={e => setForm({ ...form, nombre: e.target.value })} /></label>
            <label>URL (https)<br /><input className={`${input} w-full`} placeholder="https://nomina.miempresa.com/api/method/adms.recibir" value={form.url} onChange={e => setForm({ ...form, url: e.target.value })} /></label>
            <label>Secreto HMAC {edit !== 'new' && '(vacío = conservar)'}<br /><input type="password" className={`${input} w-full`} value={form.secreto} onChange={e => setForm({ ...form, secreto: e.target.value })} /></label>
            <label>Cabeceras extra (JSON) {edit !== 'new' && '(vacío = conservar)'}<br /><input className={`${input} w-full font-mono`} placeholder='{"Authorization": "token api_key:api_secret"}' value={form.cabeceras} onChange={e => setForm({ ...form, cabeceras: e.target.value })} /></label>
            <div className="flex flex-wrap items-center gap-4 md:col-span-2">
              {EVENTOS.map(ev => (
                <label key={ev} className="flex items-center gap-1.5">
                  <input type="checkbox" checked={form.eventos.includes(ev)} onChange={e => setForm({ ...form, eventos: e.target.checked ? [...form.eventos, ev] : form.eventos.filter(x => x !== ev) })} />
                  <span className="font-mono">{ev}</span>
                </label>
              ))}
            </div>
            <label className="flex items-center gap-2">Activo <Switch checked={form.activo} onCheckedChange={v => setForm({ ...form, activo: v })} /></label>
            <div className="md:col-span-2 flex justify-end gap-2">
              <Button size="sm" variant="ghost" onClick={() => setEdit(null)}>Cancelar</Button>
              <Button size="sm" onClick={save}><Save className="h-3.5 w-3.5 mr-1" /> Guardar</Button>
            </div>
          </div>
        )}
        <Msg m={msg} />
      </div>

      <div className={card}>
        <div className="flex items-center gap-2 text-sm font-semibold"><Link2 className="h-4 w-4 text-primary" /> Conceptos de incidencia → clave en su nómina</div>
        <p className="text-xs text-muted-foreground">Capture la clave del concepto en Frappe; viaja en cada incidencia como <code>clave_externa</code>. Un concepto inactivo no se envía.</p>
        <table className="w-full text-xs">
          <thead className="text-muted-foreground"><tr><th className="text-left">Código</th><th className="text-left">Concepto</th><th className="text-left">Tipo</th><th className="text-left">Unidad</th><th className="text-left">Clave en nómina</th><th className="text-left">Activo</th></tr></thead>
          <tbody>
            {concepts.map(c => (
              <tr key={c.codigo} className="border-t border-border/50">
                <td className="py-1 font-mono">{c.codigo}</td>
                <td>{c.nombre}</td>
                <td>{c.tipo}</td>
                <td>{c.unidad}</td>
                <td>
                  <input className={`${input} w-32 font-mono`} value={keys[c.codigo] ?? ''} disabled={!can('payroll', 'update')}
                    onChange={e => setKeys({ ...keys, [c.codigo]: e.target.value })}
                    onBlur={() => (keys[c.codigo] ?? '') !== (c.clave_externa ?? '') && updateConcept(c.codigo, { clave_externa: keys[c.codigo] || null }).then(load)} />
                </td>
                <td><Switch checked={c.activo} disabled={!can('payroll', 'update')} onCheckedChange={v => updateConcept(c.codigo, { activo: v }).then(load)} /></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
};

/* Verificar si un documento entregado salió del sistema sin cambios */
const VerifyDocument: React.FC = () => {
  const [r, setR] = useState<ExportCheck | null>(null);
  const [h, setH] = useState('');
  const [err, setErr] = useState('');
  const check = async (hash: string) => {
    setErr(''); setR(null); setH(hash);
    try { setR(await verifyExport(hash)); } catch (e) { setErr((e as Error).message); }
  };
  return (
    <div className="border-t border-border/50 pt-2 space-y-1 text-xs">
      <div className="font-semibold">Verificar un documento</div>
      <div className="flex flex-wrap items-center gap-2">
        <input type="file" accept=".pdf,.csv,.json" className="text-[11px]"
          onChange={async e => { const f = e.target.files?.[0]; if (f) check(await sha256File(f)); }} />
        <span className="text-muted-foreground">o pega el datos_sha256:</span>
        <input className={`${input} w-96 font-mono text-[10px]`} placeholder="64 caracteres hexadecimales"
          onKeyDown={e => { const v = (e.target as HTMLInputElement).value.trim(); if (e.key === 'Enter' && v.length === 64) check(v); }} />
      </div>
      {err && <div className="text-rose-400">{err}</div>}
      {r && (r.encontrado ? (
        <div className="rounded border border-emerald-500/30 bg-emerald-500/5 p-2 space-y-0.5">
          <div className="font-semibold text-emerald-400 flex items-center gap-1"><CheckCircle2 className="h-3.5 w-3.5" /> Documento auténtico: salió de este sistema sin cambios</div>
          {r.exportaciones.map(x => (
            <div key={x.id}>{x.formato.toUpperCase()} del {x.desde} al {x.hasta}{x.pin ? ` (PIN ${x.pin})` : ''} · generado por {x.generado_por} · {x.generado_en} · bitácora #{x.bitacora_seq}{x.coincide === 'datos' ? ' · coincide por datos' : ''}</div>
          ))}
        </div>
      ) : (
        <div className="rounded border border-rose-500/40 bg-rose-500/10 p-2 text-rose-300 flex items-center gap-1">
          <AlertTriangle className="h-3.5 w-3.5" /> No coincide con ninguna exportación registrada: el documento fue modificado o no salió de este sistema. <span className="font-mono text-[10px]">{h.slice(0, 16)}…</span>
        </div>
      ))}
    </div>
  );
};

/* ------------------------------------------------------------------ Parámetros */
const SettingsTab: React.FC = () => {
  const { can } = useAuth();
  const [dow, setDow] = useState(1);
  const [empresa, setEmpresa] = useState<CompanyData>({ empresa_nombre: '', empresa_rfc: '', empresa_registro_patronal: '', centro_trabajo: '', centro_domicilio: '', privacidad_responsable: '', privacidad_correo: '', privacidad_telefono: '' });
  const setE = (k: keyof CompanyData) => (e: React.ChangeEvent<HTMLInputElement>) => setEmpresa(p => ({ ...p, [k]: e.target.value }));
  const [msg, setMsg] = useState<{ text: string; ok: boolean } | null>(null);
  useEffect(() => {
    getWeekStart().then(r => setDow(r.dia_inicio_semana)).catch(() => {});
    getCompany().then(setEmpresa).catch(() => {});
  }, []);
  return (
    <div className="space-y-4">
      <div className={card}>
        <div className="flex items-center gap-2 text-sm font-semibold"><Building2 className="h-4 w-4 text-primary" /> Parámetros de la pre-nómina</div>
        <div className="flex flex-wrap items-end gap-3 text-xs">
          <label>Día de inicio de la semana de nómina<br />
            <select className={input} value={dow} disabled={!can('security', 'update')} onChange={e => setDow(Number(e.target.value))}>
              {[1, 2, 3, 4, 5, 6, 7].map(d => <option key={d} value={d}>{DIAS[d]}</option>)}
            </select>
          </label>
          <Button size="sm" disabled={!can('security', 'update')} onClick={() => putWeekStart(dow).then(() => setMsg({ text: 'Inicio de semana guardado. Afecta tope semanal, horas extra y periodos nuevos.', ok: true })).catch(e => setMsg({ text: e.message, ok: false }))}>Guardar</Button>
        </div>
        <div className="text-xs font-semibold pt-2">Datos del patrón y centro de trabajo (obligatorios en el registro de jornada, STPS)</div>
        <div className="flex flex-wrap items-end gap-3 text-xs">
          <label>Nombre o razón social<br /><input className={`${input} w-72`} value={empresa.empresa_nombre} onChange={setE('empresa_nombre')} /></label>
          <label>RFC<br /><input className={`${input} w-36 font-mono uppercase`} maxLength={13} value={empresa.empresa_rfc} onChange={setE('empresa_rfc')} /></label>
          <label>Registro patronal IMSS<br /><input className={`${input} w-36 font-mono uppercase`} maxLength={13} value={empresa.empresa_registro_patronal} onChange={setE('empresa_registro_patronal')} /></label>
          <label>Centro de trabajo<br /><input className={`${input} w-48`} value={empresa.centro_trabajo} onChange={setE('centro_trabajo')} /></label>
          <label>Domicilio del centro<br /><input className={`${input} w-80`} value={empresa.centro_domicilio} onChange={setE('centro_domicilio')} /></label>
          <label>Responsable de datos personales<br /><input className={`${input} w-64`} placeholder="Ej. Departamento de Recursos Humanos" value={empresa.privacidad_responsable || ''} onChange={setE('privacidad_responsable')} /></label>
          <label>Correo para solicitudes ARCO<br /><input type="email" className={`${input} w-56`} value={empresa.privacidad_correo || ''} onChange={setE('privacidad_correo')} /></label>
          <label>Teléfono<br /><input className={`${input} w-36`} value={empresa.privacidad_telefono || ''} onChange={setE('privacidad_telefono')} /></label>
          <Button size="sm" disabled={!can('payroll', 'update')} onClick={() => putCompany(empresa).then(r => { setEmpresa(r); setMsg({ text: 'Datos del patrón guardados (quedan en la bitácora).', ok: true }); }).catch(e => setMsg({ text: e.message, ok: false }))}>Guardar</Button>
        </div>
        <p className="text-[11px] text-muted-foreground">
          Las tolerancias de entrada se configuran por turno en <strong>Turnos &amp; Tolerancias</strong>. Regla: dentro de la tolerancia no hay
          descuento; si se rebasa, se descuenta el retardo completo (llegar 8:20 con tolerancia de 10 min descuenta 20 min).
        </p>
        <Msg m={msg} />
      </div>
      <LaborCompliancePanel />
    </div>
  );
};

export const CompliancePage: React.FC = () => {
  const [tab, setTab] = useState('integridad');
  return (
    <div className="space-y-4">
      <div>
        <h2 className="text-xl font-bold flex items-center gap-2"><Scale className="h-5 w-5 text-primary" /> Cumplimiento LFT y nómina</h2>
        <p className="text-xs text-muted-foreground">Registro electrónico de jornada (art. 132 fr. XXXIV LFT, obligatorio desde 2027), jornada máxima e integración con nómina.</p>
      </div>
      <Tabs value={tab} onValueChange={setTab}>
        <TabsList className="bg-muted/40 p-1 border border-border">
          <TabsTrigger value="integridad" className="text-xs">Integridad y registro</TabsTrigger>
          <TabsTrigger value="integracion" className="text-xs">Integración con nómina</TabsTrigger>
          <TabsTrigger value="parametros" className="text-xs">Parámetros y jornada</TabsTrigger>
          <TabsTrigger value="privacidad" className="text-xs">Privacidad</TabsTrigger>
        </TabsList>
        <TabsContent value="integridad" className="mt-4"><IntegrityTab /></TabsContent>
        <TabsContent value="integracion" className="mt-4"><IntegrationTab /></TabsContent>
        <TabsContent value="parametros" className="mt-4"><SettingsTab /></TabsContent>
        <TabsContent value="privacidad" className="mt-4"><PrivacyPanel /></TabsContent>
      </Tabs>
    </div>
  );
};
