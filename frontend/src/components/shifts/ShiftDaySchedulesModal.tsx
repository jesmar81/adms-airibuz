import React, { useEffect, useMemo, useRef, useState } from 'react';
import { AlertTriangle, CheckCircle2, Info, Save, RotateCcw, Scale } from 'lucide-react';
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription } from '@/components/ui/dialog';
import { Button } from '@/components/ui/button';
import { Switch } from '@/components/ui/switch';
import type { Shift } from '@/types';
import {
  DIAS,
  hm,
  getShiftDays,
  previewCompliance,
  putShiftDays,
  type ComplianceReport,
  type DaySchedule,
  type Hallazgo,
} from '@/api/labor';

interface Props {
  open: boolean;
  shift: Shift | null;
  onOpenChange: (open: boolean) => void;
  onSaved?: () => void;
}

interface Row {
  activo: boolean;
  hora_entrada: string;
  hora_salida: string;
  hora_inicio_comida: string;
  hora_fin_comida: string;
  comida_descontable: boolean;
  hora_inicio_descanso: string;
  hora_fin_descanso: string;
  descanso_descontable: boolean;
}

const t5 = (v?: string | null) => (v ? v.substring(0, 5) : '');

function blankRow(shift: Shift, activo: boolean): Row {
  const s: any = shift;
  return {
    activo,
    hora_entrada: t5(shift.hora_entrada) || '08:00',
    hora_salida: t5(shift.hora_salida) || '17:00',
    hora_inicio_comida: t5(s.hora_inicio_comida),
    hora_fin_comida: t5(s.hora_fin_comida),
    comida_descontable: s.comida_descontable ?? true,
    hora_inicio_descanso: t5(s.hora_inicio_picnic),
    hora_fin_descanso: t5(s.hora_fin_picnic),
    descanso_descontable: s.picnic_descontable ?? false,
  };
}

/** Minutos entre dos "HH:MM" (cruza medianoche si fin <= inicio). Aritmética entera. */
function span(a: string, b: string): number {
  if (!a || !b) return 0;
  const [ah, am] = a.split(':').map(Number);
  const [bh, bm] = b.split(':').map(Number);
  let d = bh * 60 + bm - (ah * 60 + am);
  if (d <= 0) d += 1440;
  return d;
}

function toPayload(rows: Record<number, Row>): DaySchedule[] {
  return Object.entries(rows)
    .filter(([, r]) => r.activo)
    .map(([d, r]) => {
      const comida = r.hora_inicio_comida && r.hora_fin_comida;
      const desc = r.hora_inicio_descanso && r.hora_fin_descanso;
      return {
        dia_semana: Number(d),
        hora_entrada: r.hora_entrada,
        hora_salida: r.hora_salida,
        hora_inicio_comida: comida ? r.hora_inicio_comida : null,
        hora_fin_comida: comida ? r.hora_fin_comida : null,
        minutos_comida: comida ? span(r.hora_inicio_comida, r.hora_fin_comida) : 0,
        comida_descontable: r.comida_descontable,
        hora_inicio_descanso: desc ? r.hora_inicio_descanso : null,
        hora_fin_descanso: desc ? r.hora_fin_descanso : null,
        minutos_descanso: desc ? span(r.hora_inicio_descanso, r.hora_fin_descanso) : 0,
        descanso_descontable: r.descanso_descontable,
      };
    });
}

const nivelStyle: Record<string, string> = {
  error: 'text-rose-400 border-rose-500/30 bg-rose-500/10',
  advertencia: 'text-amber-400 border-amber-500/30 bg-amber-500/10',
  info: 'text-sky-400 border-sky-500/30 bg-sky-500/10',
};

/** Agrupa hallazgos repetidos por día (mismo código y nivel) para no listar el mismo aviso cinco veces. */
function groupFindings(items: Hallazgo[]): { h: Hallazgo; dias: number[] }[] {
  const out: { h: Hallazgo; dias: number[] }[] = [];
  for (const h of items) {
    const key = (x: Hallazgo) => `${x.nivel}|${x.codigo}|${x.mensaje.replace(/^El \S+ /, '')}`;
    const prev = h.dia_semana ? out.find(o => o.dias.length > 0 && key(o.h) === key(h)) : undefined;
    if (prev && h.dia_semana) prev.dias.push(h.dia_semana);
    else out.push({ h, dias: h.dia_semana ? [h.dia_semana] : [] });
  }
  return out;
}

const FindingList: React.FC<{ items: Hallazgo[] }> = ({ items }) =>
  items.length === 0 ? null : (
    <ul className="space-y-1">
      {groupFindings(items).map(({ h, dias }, i) => (
        <li key={i} className={`text-[11px] rounded border px-2 py-1 ${nivelStyle[h.nivel] || ''}`}>
          {dias.length > 1 ? (
            <>
              <strong>{dias.map(d => DIAS[d]).join(', ')}: </strong>
              {h.mensaje.replace(/^El \S+ /, 'Cada día ')}
            </>
          ) : (
            <>
              {dias.length === 1 && <strong>{DIAS[dias[0]]}: </strong>}
              {h.mensaje}
            </>
          )}
        </li>
      ))}
    </ul>
  );

export const ShiftDaySchedulesModal: React.FC<Props> = ({ open, shift, onOpenChange, onSaved }) => {
  const [rows, setRows] = useState<Record<number, Row>>({});
  const [report, setReport] = useState<ComplianceReport | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [usesGeneral, setUsesGeneral] = useState(false);
  const timer = useRef<number | undefined>(undefined);

  useEffect(() => {
    if (!open || !shift) return;
    setError(null);
    setReport(null);
    getShiftDays(shift.id)
      .then(days => {
        const r: Record<number, Row> = {};
        const laborales: number[] = (shift as any).dias_laborales || [1, 2, 3, 4, 5];
        for (let d = 1; d <= 7; d++) r[d] = blankRow(shift, laborales.includes(d));
        days.forEach(x => {
          r[x.dia_semana] = {
            activo: true,
            hora_entrada: t5(x.hora_entrada),
            hora_salida: t5(x.hora_salida),
            hora_inicio_comida: t5(x.hora_inicio_comida),
            hora_fin_comida: t5(x.hora_fin_comida),
            comida_descontable: x.comida_descontable,
            hora_inicio_descanso: t5(x.hora_inicio_descanso),
            hora_fin_descanso: t5(x.hora_fin_descanso),
            descanso_descontable: x.descanso_descontable,
          };
        });
        setUsesGeneral(days.length === 0);
        setRows(r);
      })
      .catch(e => setError(e.message));
  }, [open, shift]);

  const payload = useMemo(() => toPayload(rows), [rows]);

  useEffect(() => {
    if (!open || payload.length === 0) {
      setReport(null);
      return;
    }
    window.clearTimeout(timer.current);
    timer.current = window.setTimeout(() => {
      previewCompliance(payload)
        .then(r => {
          setReport(r);
          setError(null);
        })
        .catch(e => setError(e.message));
    }, 350);
    return () => window.clearTimeout(timer.current);
  }, [payload, open]);

  const update = (d: number, patch: Partial<Row>) => setRows(prev => ({ ...prev, [d]: { ...prev[d], ...patch } }));

  const save = async (dias: DaySchedule[]) => {
    if (!shift) return;
    setSaving(true);
    setError(null);
    try {
      await putShiftDays(shift.id, dias);
      onSaved?.();
      onOpenChange(false);
    } catch (e: any) {
      const det = e?.data?.detail;
      setError(typeof det === 'object' && det?.mensaje ? det.mensaje : e.message);
      if (det?.cumplimiento) setReport(det.cumplimiento);
    } finally {
      setSaving(false);
    }
  };

  const sa = report?.semana_actual;
  const inputCls = 'h-7 w-[6.75rem] rounded border border-border bg-background px-1.5 text-xs font-mono';

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-6xl">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2">
            <Scale className="h-4 w-4 text-primary" /> Horario por día — {shift?.nombre}
          </DialogTitle>
          <DialogDescription>
            Captura entrada, salida, comida y descanso de cada día. El sistema valida contra la jornada máxima legal
            de la semana actual y proyecta 2026–2030 (la jornada semanal baja 2 h cada 1 de enero hasta 40 h).
            {usesGeneral && ' Este turno aún usa su horario general para todos los días.'}
          </DialogDescription>
        </DialogHeader>

        <div className="mt-4 overflow-x-auto">
          <table className="w-full text-xs">
            <thead className="text-muted-foreground">
              <tr className="border-b border-border">
                <th className="text-left py-1.5 pr-2">Día</th>
                <th className="text-left">Entrada</th>
                <th className="text-left">Salida</th>
                <th className="text-left">Comida</th>
                <th className="text-left">Desc.</th>
                <th className="text-left">Descanso / pausa</th>
                <th className="text-left">Desc.</th>
                <th className="text-right">Efectivo</th>
                <th className="text-left pl-2">Jornada</th>
              </tr>
            </thead>
            <tbody>
              {[1, 2, 3, 4, 5, 6, 7].map(d => {
                const r = rows[d];
                if (!r) return null;
                const det = report?.dias.find(x => x.dia_semana === d);
                return (
                  <tr key={d} className={`border-b border-border/50 ${r.activo ? '' : 'opacity-50'}`}>
                    <td className="py-1.5 pr-2">
                      <label className="flex items-center gap-2">
                        <Switch checked={r.activo} onCheckedChange={v => update(d, { activo: v })} />
                        <span className="font-semibold w-20">{DIAS[d]}</span>
                      </label>
                    </td>
                    {r.activo ? (
                      <>
                        <td><input type="time" className={inputCls} value={r.hora_entrada} onChange={e => update(d, { hora_entrada: e.target.value })} /></td>
                        <td><input type="time" className={inputCls} value={r.hora_salida} onChange={e => update(d, { hora_salida: e.target.value })} /></td>
                        <td className="whitespace-nowrap">
                          <input type="time" className={inputCls} value={r.hora_inicio_comida} onChange={e => update(d, { hora_inicio_comida: e.target.value })} />
                          <span className="mx-1">–</span>
                          <input type="time" className={inputCls} value={r.hora_fin_comida} onChange={e => update(d, { hora_fin_comida: e.target.value })} />
                        </td>
                        <td title="Si se descuenta, no cuenta como tiempo de trabajo">
                          <Switch checked={r.comida_descontable} onCheckedChange={v => update(d, { comida_descontable: v })} />
                        </td>
                        <td className="whitespace-nowrap">
                          <input type="time" className={inputCls} value={r.hora_inicio_descanso} onChange={e => update(d, { hora_inicio_descanso: e.target.value })} />
                          <span className="mx-1">–</span>
                          <input type="time" className={inputCls} value={r.hora_fin_descanso} onChange={e => update(d, { hora_fin_descanso: e.target.value })} />
                        </td>
                        <td>
                          <Switch checked={r.descanso_descontable} onCheckedChange={v => update(d, { descanso_descontable: v })} />
                        </td>
                        <td className="text-right font-mono font-semibold">{det ? hm(det.efectivo_minutos) : '…'}</td>
                        <td className="pl-2 text-muted-foreground">
                          {det ? `${det.tipo_jornada} (máx ${hm(det.jornada_diaria_legal_minutos)})` : ''}
                        </td>
                      </>
                    ) : (
                      <td colSpan={8} className="text-muted-foreground italic">Día de descanso</td>
                    )}
                  </tr>
                );
              })}
            </tbody>
          </table>
          <p className="text-[11px] text-muted-foreground mt-1">
            Comida o descanso <strong>descontable</strong> = el trabajador sale de la fuente de trabajo y no se paga
            (art. 64 LFT). Si no puede salir durante la comida, desactívelo: se considera tiempo efectivo.
          </p>
        </div>

        {report && sa && (
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4 mt-4">
            <div className={`rounded-lg border p-3 space-y-2 ${sa.cumple ? 'border-emerald-500/30 bg-emerald-500/5' : 'border-rose-500/40 bg-rose-500/10'}`}>
              <div className="flex items-center gap-2 text-sm font-semibold">
                {sa.cumple ? <CheckCircle2 className="h-4 w-4 text-emerald-400" /> : <AlertTriangle className="h-4 w-4 text-rose-400" />}
                Semana actual ({sa.limites.semana_inicio} al {sa.limites.semana_fin})
              </div>
              <div className="grid grid-cols-3 gap-2 text-xs">
                <div><div className="text-muted-foreground">Programado</div><div className="font-mono text-base font-bold">{hm(sa.efectivo_semanal_minutos)}</div></div>
                <div><div className="text-muted-foreground">Máximo legal</div><div className="font-mono text-base font-bold">{hm(sa.limites.jornada_ordinaria_max_minutos)}</div></div>
                <div><div className="text-muted-foreground">Holgura</div><div className={`font-mono text-base font-bold ${sa.holgura_minutos < 0 ? 'text-rose-400' : ''}`}>{hm(sa.holgura_minutos)}</div></div>
              </div>
              <FindingList items={sa.hallazgos} />
              {report.primera_semana_que_no_cumple && (
                <div className="text-[11px] rounded border border-amber-500/30 bg-amber-500/10 text-amber-300 px-2 py-1">
                  <Info className="inline h-3 w-3 mr-1" />
                  Dejará de cumplir a partir de la semana del <strong>{report.primera_semana_que_no_cumple.semana_inicio}</strong>{' '}
                  (excede {hm(report.primera_semana_que_no_cumple.excede_minutos)} sobre el tope de{' '}
                  {hm(report.primera_semana_que_no_cumple.tope_minutos)}).
                </div>
              )}
            </div>

            <div className="rounded-lg border border-border p-3">
              <div className="text-sm font-semibold mb-2">Proyección por año (reforma 40 h)</div>
              <table className="w-full text-xs">
                <thead className="text-muted-foreground">
                  <tr><th className="text-left">Año</th><th className="text-right">Tope semanal</th><th className="text-right">Extra dobles máx.</th><th className="text-right">Holgura</th><th className="text-right">Estado</th></tr>
                </thead>
                <tbody>
                  {report.proyeccion.map(p => (
                    <tr key={p.anio} className="border-t border-border/50">
                      <td className="py-1">{p.anio}</td>
                      <td className="text-right font-mono">{p.tope_semanal_horas} h</td>
                      <td className="text-right font-mono">{p.tope_extra_dobles_horas} h</td>
                      <td className="text-right font-mono">{hm(p.semana_normal.holgura_minutos)}</td>
                      <td className="text-right">
                        {p.cumple ? <span className="text-emerald-400">Cumple</span> : <span className="text-rose-400 font-semibold">No cumple</span>}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
              <p className="text-[11px] text-muted-foreground mt-2">
                La semana que cruza el 1 de enero usa el tope más estricto de los dos años.
              </p>
            </div>
          </div>
        )}

        {error && <div className="mt-3 text-xs rounded border border-rose-500/40 bg-rose-500/10 text-rose-300 px-3 py-2">{error}</div>}

        <div className="flex justify-between gap-2 mt-4">
          <Button variant="outline" size="sm" disabled={saving} onClick={() => save([])} title="Borra el horario por día y vuelve al horario general del turno">
            <RotateCcw className="h-3.5 w-3.5 mr-1" /> Usar horario general
          </Button>
          <div className="flex gap-2">
            <Button variant="ghost" size="sm" onClick={() => onOpenChange(false)}>Cancelar</Button>
            <Button size="sm" disabled={saving || payload.length === 0 || (sa ? !sa.cumple : false)} onClick={() => save(payload)}>
              <Save className="h-3.5 w-3.5 mr-1" /> {saving ? 'Guardando…' : 'Guardar horario'}
            </Button>
          </div>
        </div>
      </DialogContent>
    </Dialog>
  );
};
