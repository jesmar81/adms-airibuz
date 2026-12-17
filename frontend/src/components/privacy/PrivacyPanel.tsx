import React, { useCallback, useEffect, useState } from 'react';
import { FileText, ShieldCheck, Printer } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import { useAuth } from '@/context/AuthContext';
import { fechaMx } from '@/lib/utils';
import {
  descargarAviso, descargarFormatos, getAvisoInfo, getConsentEstado, registrarConsentimiento,
  type AvisoInfo, type ConsentFila, type ConsentResumen,
} from '@/api/privacidad';

const card = 'rounded-xl border border-border/80 bg-card p-4 space-y-3';
const input = 'h-8 rounded border border-border bg-background px-2 text-xs';
const FALTA: Record<string, string> = {
  empresa_nombre: 'razón social', centro_domicilio: 'domicilio', privacidad_correo: 'correo de datos personales',
};

const badge = (f: ConsentFila) => {
  if (f.estado === 'otorgado' && f.aviso_vigente)
    return <Badge variant="outline" className="bg-emerald-500/15 text-emerald-400 border-emerald-500/30">Firmado {f.fecha_firma}</Badge>;
  if (f.estado !== 'sin_registro')
    return <Badge variant="outline" className="bg-amber-500/15 text-amber-400 border-amber-500/30">Firmó aviso anterior</Badge>;
  return <Badge variant="outline" className="bg-slate-500/15 text-slate-300 border-slate-500/30">Sin firmar</Badge>;
};

/** Aviso de privacidad y acuse de recibo y conformidad firmado por cada trabajador (usos y alcances de su huella). */
export const PrivacyPanel: React.FC = () => {
  const { can } = useAuth();
  const canEdit = can('employees', 'update');
  const [data, setData] = useState<ConsentResumen | null>(null);
  const [aviso, setAviso] = useState<AvisoInfo | null>(null);
  const [form, setForm] = useState<{ pin: string; fecha: string; obs: string } | null>(null);
  const [msg, setMsg] = useState<{ text: string; ok: boolean } | null>(null);
  const [q, setQ] = useState('');

  const load = useCallback(() => {
    getConsentEstado().then(setData).catch(e => setMsg({ text: e.message, ok: false }));
    getAvisoInfo().then(setAviso).catch(() => {});
  }, []);
  useEffect(load, [load]);
  const err = (e: any) => setMsg({ text: typeof e?.data?.detail === 'string' ? e.data.detail : e.message, ok: false });

  const guardar = async () => {
    if (!form) return;
    try {
      const r = await registrarConsentimiento({ pin: form.pin, tipo: 'otorgado', fecha_firma: form.fecha, observaciones: form.obs || undefined });
      setMsg({ text: `Acuse registrado con folio ${r.folio}.`, ok: true });
      setForm(null);
      load();
    } catch (e) { err(e); }
  };

  const filas = (data?.trabajadores || []).filter(f => !q || f.pin.includes(q) || (f.nombre || '').toLowerCase().includes(q.toLowerCase()));

  return (
    <div className="space-y-4">
      <div className={card}>
        <div className="flex items-center gap-2 text-sm font-semibold"><ShieldCheck className="h-4 w-4 text-primary" /> Aviso de privacidad y acuse de conformidad</div>
        <p className="text-xs text-muted-foreground">
          La huella es el único medio de registro (en el reloj) y va en tinta en acuses y recibos de nómina. Entrega a cada trabajador el aviso,
          recaba su firma en el <b>acuse de recibo y conformidad</b> (usos y alcances de su huella) y captúralo aquí. Sin acuse firmado no se
          puede enrolar su huella. Si a alguien no le lee la huella, el supervisor registra su checada manual con autorización.
        </p>
        {aviso && (
          <div className="text-xs">
            Aviso vigente: versión <b>{aviso.version}</b> · huella <code className="text-[10px]">{aviso.sha256.slice(0, 16)}…</code>
            {aviso.datos_faltantes.length > 0 && (
              <span className="text-amber-400"> · Falta capturar en Parámetros: {aviso.datos_faltantes.map(k => FALTA[k] || k).join(', ')}</span>
            )}
          </div>
        )}
        <div className="flex flex-wrap gap-2">
          <Button size="sm" variant="outline" onClick={() => descargarAviso().catch(err)}><FileText className="h-3.5 w-3.5 mr-1" /> Aviso de privacidad (para publicar)</Button>
          <Button size="sm" onClick={() => descargarFormatos().catch(err)}><Printer className="h-3.5 w-3.5 mr-1" /> Imprimir acuses pendientes ({data?.pendientes ?? 0})</Button>
        </div>
        {data && <div className="text-xs text-muted-foreground">{data.otorgados} de {data.total} trabajadores con acuse firmado.</div>}
      </div>

      {form && (
        <div className={card}>
          <div className="text-sm font-semibold">Capturar acuse firmado · PIN {form.pin}</div>
          <div className="flex flex-wrap items-end gap-3 text-xs">
            <label>Fecha de la firma<br /><input type="date" className={input} max={fechaMx()} value={form.fecha} onChange={e => setForm({ ...form, fecha: e.target.value })} /></label>
            <label className="flex-1 min-w-[200px]">Observaciones<br /><input className={`${input} w-full`} value={form.obs} onChange={e => setForm({ ...form, obs: e.target.value })} /></label>
            <Button size="sm" onClick={guardar}>Guardar</Button>
            <Button size="sm" variant="ghost" onClick={() => setForm(null)}>Cancelar</Button>
          </div>
          <p className="text-[11px] text-muted-foreground">El registro no se puede editar ni borrar (queda en la bitácora). Guarda el acuse en papel en el expediente.</p>
        </div>
      )}

      <div className={card}>
        <div className="flex items-center justify-between gap-2">
          <div className="text-sm font-semibold">Trabajadores</div>
          <input className={`${input} w-56`} placeholder="Buscar PIN o nombre" value={q} onChange={e => setQ(e.target.value)} />
        </div>
        <table className="w-full text-xs">
          <thead className="text-muted-foreground"><tr><th className="text-left">PIN</th><th className="text-left">Nombre</th><th className="text-left">Acuse</th><th></th></tr></thead>
          <tbody>
            {filas.map(f => (
              <tr key={f.pin} className="border-t border-border/50">
                <td className="py-1.5 font-mono">{f.pin}</td>
                <td>{f.nombre}</td>
                <td>{badge(f)}</td>
                <td className="text-right space-x-2 whitespace-nowrap">
                  <button className="text-primary hover:underline" onClick={() => descargarFormatos([f.pin]).catch(err)}>Imprimir</button>
                  {canEdit && !(f.estado === 'otorgado' && f.aviso_vigente) && <button className="text-primary hover:underline" onClick={() => setForm({ pin: f.pin, fecha: fechaMx(), obs: '' })}>Capturar firma</button>}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {msg && <div className={`text-xs ${msg.ok ? 'text-emerald-400' : 'text-rose-400'}`}>{msg.text}</div>}
    </div>
  );
};
