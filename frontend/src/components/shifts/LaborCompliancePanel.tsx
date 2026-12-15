import { hm } from '@/lib/utils';
import React, { useEffect, useState } from 'react';
import { AlertTriangle, CheckCircle2, Scale } from 'lucide-react';
import { getAssignmentsCompliance, getLaborLimits, type AssignmentCompliance } from '@/api/labor';

/** Topes legales vigentes y trabajadores cuyo horario dejará de cumplir en algún 1 de enero. */
export const LaborCompliancePanel: React.FC<{ refreshKey?: unknown }> = ({ refreshKey }) => {
  const [limits, setLimits] = useState<Awaited<ReturnType<typeof getLaborLimits>> | null>(null);
  const [rows, setRows] = useState<AssignmentCompliance[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    Promise.all([getLaborLimits(), getAssignmentsCompliance()])
      .then(([l, a]) => {
        setLimits(l);
        setRows(a.asignaciones);
      })
      .catch(e => setError(e.message));
  }, [refreshKey]);

  if (error) return <div className="text-xs text-rose-400">{error}</div>;
  if (!limits) return null;
  const failing = rows.filter(r => r.incumple_desde);
  const s = limits.semana;

  return (
    <div className="rounded-xl border border-border/80 bg-card p-4 space-y-3">
      <div className="flex items-center gap-2 text-sm font-semibold">
        <Scale className="h-4 w-4 text-primary" /> Jornada máxima legal
      </div>
      <div className="grid grid-cols-2 md:grid-cols-6 gap-2 text-xs">
        {limits.calendario.map(c => (
          <div key={c.anio} className={`rounded-lg border p-2 ${new Date().getFullYear() === c.anio ? 'border-primary/60 bg-primary/5' : 'border-border/60'}`}>
            <div className="text-muted-foreground">{c.anio}</div>
            <div className="font-mono font-bold text-base">{c.jornada_ordinaria_max_horas} h</div>
            <div className="text-[10px] text-muted-foreground">extra dobles ≤ {c.extra_dobles_max_horas} h/sem</div>
          </div>
        ))}
        <div className="rounded-lg border border-border/60 p-2">
          <div className="text-muted-foreground">Semana actual</div>
          <div className="font-mono font-bold text-base">{hm(s.jornada_ordinaria_max_minutos)}</div>
          <div className="text-[10px] text-muted-foreground">{s.semana_inicio} al {s.semana_fin}</div>
        </div>
      </div>
      {failing.length === 0 ? (
        <div className="text-xs text-emerald-400 flex items-center gap-1.5">
          <CheckCircle2 className="h-3.5 w-3.5" /> Todos los horarios asignados cumplen hasta 2030.
        </div>
      ) : (
        <div className="space-y-1">
          <div className="text-xs text-amber-400 flex items-center gap-1.5 font-semibold">
            <AlertTriangle className="h-3.5 w-3.5" /> {failing.length} asignación(es) dejarán de cumplir — ajuste el horario antes de esa fecha:
          </div>
          <table className="w-full text-xs">
            <thead className="text-muted-foreground">
              <tr><th className="text-left">Trabajador</th><th className="text-left">Turno</th><th className="text-right">Programado</th><th className="text-right">Desde semana</th><th className="text-right">Tope</th><th className="text-right">Excede</th></tr>
            </thead>
            <tbody>
              {failing.map(r => (
                <tr key={`${r.pin}-${r.turno_id}-${r.asignado_desde}`} className="border-t border-border/50">
                  <td className="py-1">{r.pin} · {r.nombre}</td>
                  <td>{r.turno}</td>
                  <td className="text-right font-mono">{hm(r.efectivo_semanal_minutos)}</td>
                  <td className="text-right font-mono">{r.incumple_desde!.semana_inicio}</td>
                  <td className="text-right font-mono">{hm(r.incumple_desde!.tope_minutos)}</td>
                  <td className="text-right font-mono text-rose-400">{hm(r.incumple_desde!.excede_minutos)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <p className="text-[10px] text-muted-foreground">{limits.fundamento}</p>
    </div>
  );
};
