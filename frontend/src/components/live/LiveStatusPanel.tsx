import React, { useCallback, useEffect, useState } from 'react';
import { AlertTriangle, Clock, Coffee, RefreshCw, UserX, Users, LogOut, ChevronDown, ChevronRight, Send, DoorOpen } from 'lucide-react';
import { Button } from '@/components/ui/button';
import {
  createAdjustment,
  faltanteInfo,
  getLiveStatus,
  TIPOS_CHECADA,
  type LiveChecada,
  type LiveEstado,
  type LiveStatus,
  type LiveTrabajador,
} from '@/api/live';

const ESTADO_UI: Record<LiveEstado, { label: string; cls: string }> = {
  no_ha_llegado: { label: 'No ha llegado', cls: 'text-rose-300 border-rose-500/40 bg-rose-500/10' },
  no_se_presento: { label: 'No se presentó', cls: 'text-rose-300 border-rose-500/40 bg-rose-500/10' },
  no_ha_regresado: { label: 'No ha regresado', cls: 'text-rose-300 border-rose-500/40 bg-rose-500/10' },
  checada_faltante: { label: 'Falta checada', cls: 'text-amber-300 border-amber-500/40 bg-amber-500/10' },
  sin_salida: { label: 'Sin checada de salida', cls: 'text-amber-300 border-amber-500/40 bg-amber-500/10' },
  regreso_tarde: { label: 'Regresó tarde', cls: 'text-amber-300 border-amber-500/40 bg-amber-500/10' },
  retardo: { label: 'Retardo', cls: 'text-amber-300 border-amber-500/30' },
  en_pausa: { label: 'En pausa', cls: 'text-sky-300 border-sky-500/40 bg-sky-500/10' },
  trabajando: { label: 'Trabajando', cls: 'text-emerald-300 border-emerald-500/40 bg-emerald-500/10' },
  por_llegar: { label: 'Por llegar', cls: 'text-muted-foreground border-border' },
  salio: { label: 'Ya salió', cls: 'text-muted-foreground border-border' },
};

const ALERTA: LiveEstado[] = ['no_ha_llegado', 'no_se_presento', 'no_ha_regresado', 'checada_faltante', 'sin_salida', 'regreso_tarde'];

/** Formulario corto: solicitud de ajuste (requiere aprobación de otra persona). */
const AjusteForm: React.FC<{
  t: LiveTrabajador;
  checada?: LiveChecada;
  tipoInicial: number;
  horaInicial: string;
  onDone: (msg: string) => void;
  onCancel: () => void;
}> = ({ t, checada, tipoInicial, horaInicial, onDone, onCancel }) => {
  const [tipo, setTipo] = useState(tipoInicial);
  const [hora, setHora] = useState(horaInicial);
  const [motivo, setMotivo] = useState('');
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const enviar = async () => {
    if (motivo.trim().length < 10) {
      setErr('Escribe el motivo (mínimo 10 caracteres).');
      return;
    }
    setBusy(true);
    setErr(null);
    try {
      // Fecha local de la jornada + hora capturada -> ISO con zona de México (-06:00)
      const iso = `${t.fecha}T${hora}:00-06:00`;
      await createAdjustment({
        tipo_ajuste: checada?.id ? 'editar' : 'agregar',
        attendance_log_id: checada?.id ?? null,
        pin: t.pin,
        fecha_hora_ajuste: iso,
        sentido: tipo,
        motivo: motivo.trim(),
      });
      onDone('Solicitud de ajuste creada. Debe aprobarla otra persona (admin) para que cuente en el cálculo.');
    } catch (e: any) {
      setErr(e?.data?.detail ? String(e.data.detail) : e.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="mt-2 rounded-lg border border-border/70 bg-muted/30 p-2.5 space-y-2 text-xs">
      <div className="flex flex-wrap items-center gap-2">
        <span className="text-muted-foreground">{checada?.id ? 'Definir checada de las' : 'Agregar checada a las'}</span>
        <input
          type="time"
          value={hora}
          onChange={e => setHora(e.target.value)}
          disabled={!!checada?.id}
          className="h-7 rounded border border-input bg-card px-1.5 font-mono"
        />
        <span className="text-muted-foreground">como</span>
        <select value={tipo} onChange={e => setTipo(Number(e.target.value))} className="h-7 rounded border border-input bg-card px-1.5">
          {TIPOS_CHECADA.map(o => (
            <option key={o.value} value={o.value}>
              {o.label}
            </option>
          ))}
        </select>
      </div>
      <input
        value={motivo}
        onChange={e => setMotivo(e.target.value)}
        placeholder="Motivo (ej. olvidó checar el regreso de comida, confirmado por su supervisor)"
        className="h-7 w-full rounded border border-input bg-card px-2"
      />
      {err && <p className="text-rose-300">{err}</p>}
      <div className="flex gap-2">
        <Button size="sm" className="h-6 px-2 text-[10px]" disabled={busy} onClick={enviar}>
          <Send className="h-3 w-3 mr-1" /> Solicitar ajuste
        </Button>
        <Button size="sm" variant="ghost" className="h-6 px-2 text-[10px]" onClick={onCancel}>
          Cancelar
        </Button>
      </div>
    </div>
  );
};

/** "Terminar jornada": la salida a la pausa se define como su salida del día (requiere aprobación). */
const RAZONES_FIN = [
  { label: 'Permiso con goce de sueldo', conGoce: true },
  { label: 'Permiso sin goce de sueldo', conGoce: false },
  { label: 'Decidió no regresar', conGoce: false },
  { label: 'Otro motivo', conGoce: false },
];

const TerminarJornadaForm: React.FC<{
  t: LiveTrabajador;
  checada: LiveChecada;
  onDone: (msg: string) => void;
  onCancel: () => void;
}> = ({ t, checada, onDone, onCancel }) => {
  const [razon, setRazon] = useState(RAZONES_FIN[1]);
  const [nota, setNota] = useState('');
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const enviar = async () => {
    if (razon.label === 'Otro motivo' && nota.trim().length < 5) {
      setErr('Escribe el motivo.');
      return;
    }
    setBusy(true);
    setErr(null);
    try {
      await createAdjustment({
        tipo_ajuste: 'editar',
        attendance_log_id: checada.id,
        pin: t.pin,
        fecha_hora_ajuste: `${t.fecha}T${checada.hora}:00-06:00`,
        sentido: 1,
        motivo: `Terminar jornada: ${razon.label}${nota.trim() ? ` - ${nota.trim()}` : ''}`,
        con_goce_sueldo: razon.conGoce,
      });
      onDone(
        `Fin de jornada de ${t.nombre} a las ${checada.hora} solicitado (${razon.label.toLowerCase()}). Debe aprobarlo otra persona (admin); ` +
          (razon.conGoce ? 'el resto del horario se paga y no se descuenta.' : 'el resto del horario se descuenta.'),
      );
    } catch (e: any) {
      setErr(e?.data?.detail ? String(e.data.detail) : e.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="mt-2 rounded-lg border border-rose-500/30 bg-rose-500/5 p-2.5 space-y-2 text-xs">
      <p>
        Su jornada termina a las <span className="font-mono font-semibold">{checada.hora}</span> (cuando salió a {t.pausa_actual?.tipo}).
        {razon.conGoce
          ? ' El resto del horario se paga como permiso con goce (no se descuenta).'
          : ' El resto del horario se descuenta como tiempo no laborado.'}
      </p>
      <div className="flex flex-wrap gap-3">
        {RAZONES_FIN.map(r => (
          <label key={r.label} className="flex items-center gap-1 cursor-pointer">
            <input type="radio" checked={razon.label === r.label} onChange={() => setRazon(r)} /> {r.label}
          </label>
        ))}
      </div>
      <input
        value={nota}
        onChange={e => setNota(e.target.value)}
        placeholder={razon.label === 'Otro motivo' ? 'Motivo' : 'Nota (opcional, ej. quién autorizó el permiso)'}
        className="h-7 w-full rounded border border-input bg-card px-2"
      />
      {err && <p className="text-rose-300">{err}</p>}
      <div className="flex gap-2">
        <Button size="sm" className="h-6 px-2 text-[10px]" disabled={busy} onClick={enviar}>
          <DoorOpen className="h-3 w-3 mr-1" /> Terminar jornada
        </Button>
        <Button size="sm" variant="ghost" className="h-6 px-2 text-[10px]" onClick={onCancel}>
          Cancelar
        </Button>
      </div>
    </div>
  );
};

export const LiveStatusPanel: React.FC<{ refreshKey?: number; onMessage?: (m: string) => void }> = ({ refreshKey, onMessage }) => {
  const [data, setData] = useState<LiveStatus | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [soloAlertas, setSoloAlertas] = useState(true);
  const [abierto, setAbierto] = useState<string | null>(null);
  const [form, setForm] = useState<{ pin: string; checada?: LiveChecada; tipo: number; hora: string } | null>(null);
  const [finPin, setFinPin] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      setData(await getLiveStatus());
      setError(null);
    } catch (e: any) {
      setError(e.message || 'No se pudo cargar el estado en vivo.');
    }
  }, []);

  useEffect(() => {
    load();
    const t = window.setInterval(load, 30000);
    return () => window.clearInterval(t);
  }, [load]);

  // Cada checada nueva que llega por WebSocket refresca el reporte.
  useEffect(() => {
    if (refreshKey) load();
  }, [refreshKey, load]);

  const r = data?.resumen ?? {};
  const lista = (data?.trabajadores ?? []).filter(t => !soloAlertas || ALERTA.includes(t.estado));
  const ahoraHHMM = new Date().toTimeString().slice(0, 5);

  const tarjeta = (label: string, valor: number | undefined, icon: React.ReactNode, cls: string) => (
    <div className="rounded-xl border border-border/80 bg-card/70 p-3 flex items-center justify-between">
      <div>
        <div className="text-[11px] text-muted-foreground uppercase font-semibold">{label}</div>
        <div className={`text-xl font-bold font-mono ${cls}`}>{valor ?? 0}</div>
      </div>
      {icon}
    </div>
  );

  return (
    <div className="rounded-xl border border-border/80 bg-card p-4 space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="text-sm font-semibold flex items-center gap-1.5">
            <Users className="h-4 w-4 text-primary" /> Asistencia de hoy en vivo
          </h2>
          <p className="text-[11px] text-muted-foreground">
            {data ? `Actualizado ${new Date(data.ahora).toLocaleTimeString('es-MX', { hour: '2-digit', minute: '2-digit', timeZone: 'America/Mexico_City' })}` : 'Cargando…'}
            {data?.festivo && ` · Día festivo: ${data.festivo}`}
            {' · '}se actualiza con cada checada y cada 30 s
          </p>
        </div>
        <div className="flex items-center gap-2">
          <label className="text-xs flex items-center gap-1.5 cursor-pointer">
            <input type="checkbox" checked={soloAlertas} onChange={e => setSoloAlertas(e.target.checked)} />
            Solo pendientes
          </label>
          <Button variant="outline" size="sm" className="h-7 text-xs" onClick={load}>
            <RefreshCw className="h-3.5 w-3.5 mr-1" /> Actualizar
          </Button>
        </div>
      </div>

      {error && <div className="text-xs text-rose-300">{error}</div>}

      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-2">
        {tarjeta('Esperados', r.esperados, <Users className="h-4 w-4 text-primary" />, 'text-foreground')}
        {tarjeta('Presentes', r.presentes, <Clock className="h-4 w-4 text-emerald-400" />, 'text-emerald-400')}
        {tarjeta('No han llegado', (r.no_han_llegado ?? 0) + (r.no_se_presentaron ?? 0), <UserX className="h-4 w-4 text-rose-400" />, 'text-rose-400')}
        {tarjeta('En pausa', r.en_pausa, <Coffee className="h-4 w-4 text-sky-400" />, 'text-sky-400')}
        {tarjeta('No han regresado', r.no_han_regresado, <AlertTriangle className="h-4 w-4 text-rose-400" />, 'text-rose-400')}
        {tarjeta('Regresaron tarde', r.regresaron_tarde, <LogOut className="h-4 w-4 text-amber-400" />, 'text-amber-400')}
      </div>
      {((r.checadas_faltantes ?? 0) > 0 || (r.sin_salida ?? 0) > 0 || (r.justificados ?? 0) > 0) && (
        <p className="text-[11px] text-muted-foreground">
          {r.checadas_faltantes ? `${r.checadas_faltantes} con checada faltante · ` : ''}
          {r.sin_salida ? `${r.sin_salida} sin checada de salida · ` : ''}
          {r.justificados ? `${r.justificados} con incidencia justificada (vacaciones, incapacidad, permiso)` : ''}
        </p>
      )}

      <div className="divide-y divide-border/60 rounded-lg border border-border/70">
        {lista.length === 0 && (
          <div className="p-3 text-xs text-muted-foreground">
            {soloAlertas ? 'Sin pendientes: todos llegaron y regresaron a tiempo.' : 'No hay trabajadores esperados hoy.'}
          </div>
        )}
        {lista.map(t => {
          const ui = ESTADO_UI[t.estado];
          const open = abierto === t.pin;
          const pa = t.pausa_actual;
          // Checada con la que salió a la pausa de la que no ha regresado.
          const checadaPausa = pa ? [...t.checadas].reverse().find(c => c.id && c.hora === pa.salida) : undefined;
          return (
            <div key={t.pin} className="p-2.5 text-xs">
              <button className="w-full flex items-center justify-between gap-2 text-left" onClick={() => setAbierto(open ? null : t.pin)}>
                <span className="flex items-center gap-1.5 min-w-0">
                  {open ? <ChevronDown className="h-3.5 w-3.5 shrink-0" /> : <ChevronRight className="h-3.5 w-3.5 shrink-0" />}
                  <span className="font-semibold truncate">{t.nombre}</span>
                  <span className="text-muted-foreground shrink-0">PIN {t.pin}</span>
                </span>
                <span className="flex items-center gap-2 shrink-0">
                  <span className="text-muted-foreground hidden sm:inline">
                    {t.estado === 'no_ha_llegado' && `entrada ${t.entrada_programada} · ${t.minutos_sin_llegar} min sin llegar`}
                    {t.estado === 'no_ha_regresado' && t.pausa_actual &&
                      `salió a ${t.pausa_actual.tipo} ${t.pausa_actual.salida} · debía volver ${t.pausa_actual.debe_regresar} · +${t.pausa_actual.exceso} min` +
                        (t.pausa_actual.fin_jornada_por_aprobar ? ' · fin de jornada por aprobar' : '')}
                    {t.estado === 'en_pausa' && t.pausa_actual &&
                      `en ${t.pausa_actual.tipo} desde ${t.pausa_actual.salida} · vuelve ${t.pausa_actual.debe_regresar}`}
                    {t.estado === 'regreso_tarde' &&
                      t.pausas.filter(p => p.exceso).map(p => `${p.tipo} ${p.salida}-${p.regreso} (+${p.exceso} min)`).join(' · ')}
                    {t.estado === 'retardo' && `entró ${t.entrada} · ${t.minutos_retardo} min tarde`}
                    {t.estado === 'checada_faltante' && `falta: ${t.faltantes.map(f => faltanteInfo(f).label).join(', ')}`}
                    {t.estado === 'sin_salida' && `salida programada ${t.salida_programada}`}
                    {t.estado === 'trabajando' && `entró ${t.entrada}`}
                  </span>
                  <span className={`text-[10px] font-semibold rounded border px-1.5 py-0.5 ${ui.cls}`}>{ui.label}</span>
                </span>
              </button>

              {open && (
                <div className="mt-2 ml-5 space-y-1.5">
                  <p className="text-muted-foreground">
                    Horario {t.entrada_programada}–{t.salida_programada} · tolerancia {t.tolerancia_minutos} min
                  </p>
                  {t.checadas.length === 0 && <p className="text-muted-foreground">Sin checadas hoy.</p>}
                  {t.checadas.map((c, i) => (
                    <div key={i} className="flex items-center gap-2">
                      <span className="font-mono">{c.hora}</span>
                      <span className={c.ignorada ? 'text-muted-foreground line-through' : ''}>{c.tipo_nombre}</span>
                      {c.definida && <span className="text-[10px] text-sky-300">(definida por persona)</span>}
                      {c.id && (
                        <button
                          className="text-[10px] underline text-primary"
                          onClick={() => setForm({ pin: t.pin, checada: c, tipo: c.tipo ?? 0, hora: c.hora })}
                        >
                          cambiar tipo
                        </button>
                      )}
                    </div>
                  ))}
                  {t.faltantes.map(f => {
                    const fi = faltanteInfo(f);
                    return (
                      <div key={f} className="flex items-center gap-2 text-amber-300">
                        <span>Falta: {fi.label}</span>
                        <button
                          className="text-[10px] underline text-primary"
                          onClick={() => setForm({ pin: t.pin, tipo: fi.tipo, hora: ahoraHHMM })}
                        >
                          agregar checada
                        </button>
                      </div>
                    );
                  })}
                  {pa && checadaPausa && (t.estado === 'no_ha_regresado' || t.estado === 'en_pausa') && (
                    pa.fin_jornada_por_aprobar ? (
                      <p className="text-sky-300">Fin de jornada a las {pa.salida} solicitado: falta que lo apruebe un admin.</p>
                    ) : (
                      <button
                        className="text-[10px] font-semibold rounded border border-rose-500/40 px-2 py-0.5 text-rose-300 hover:bg-rose-500/10"
                        onClick={() => setFinPin(t.pin)}
                      >
                        Terminar jornada (no regresa)
                      </button>
                    )
                  )}
                  {finPin === t.pin && checadaPausa && (
                    <TerminarJornadaForm
                      t={t}
                      checada={checadaPausa}
                      onCancel={() => setFinPin(null)}
                      onDone={msg => {
                        setFinPin(null);
                        onMessage?.(msg);
                        load();
                      }}
                    />
                  )}
                  {(t.estado === 'no_ha_llegado' || t.estado === 'no_se_presento') && (
                    <button className="text-[10px] underline text-primary" onClick={() => setForm({ pin: t.pin, tipo: 0, hora: t.entrada_programada })}>
                      agregar entrada
                    </button>
                  )}
                  {form && form.pin === t.pin && (
                    <AjusteForm
                      t={t}
                      checada={form.checada}
                      tipoInicial={form.tipo}
                      horaInicial={form.hora}
                      onCancel={() => setForm(null)}
                      onDone={msg => {
                        setForm(null);
                        onMessage?.(msg);
                        load();
                      }}
                    />
                  )}
                </div>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
};
