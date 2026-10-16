import React from 'react';
import {
  Table,
  TableHeader,
  TableBody,
  TableHead,
  TableRow,
  TableCell,
} from '@/components/ui/table';
import { Badge } from '@/components/ui/badge';
import { formatTime, formatDate } from '@/lib/utils';
import type { AttendanceSummary, SummaryStatus } from '@/types';
import { LogOut, Sparkles, Utensils } from 'lucide-react';

interface SummaryTableProps {
  summaries: AttendanceSummary[];
}

export const SummaryTable: React.FC<SummaryTableProps> = ({ summaries }) => {
  const getStatusBadge = (item: AttendanceSummary) => {
    const status = item.status;
    const retardoMinutos = item.retardo_minutos;

    if (item.tipo_incidencia) {
      if (item.tipo_incidencia.startsWith('incapacidad')) {
        return (
          <Badge className="text-[10px] bg-amber-500/15 text-amber-400 border border-amber-500/30 font-semibold flex items-center gap-1">
            Incapacidad IMSS ({item.numero_incapacidad_imss || 'Folio'})
          </Badge>
        );
      }
      if (item.tipo_incidencia === 'vacaciones') {
        return (
          <Badge className="text-[10px] bg-sky-500/15 text-sky-400 border border-sky-500/30 font-semibold">
            Vacaciones (Art. 76 LFT)
          </Badge>
        );
      }
      if (item.tipo_incidencia === 'falta_injustificada') {
        return (
          <Badge variant="destructive" className="text-[10px] font-semibold">
            Falta Injustificada
          </Badge>
        );
      }
      if (item.tipo_incidencia.includes('justificada') || item.tipo_incidencia.startsWith('permiso')) {
        return (
          <Badge className="text-[10px] bg-emerald-500/15 text-emerald-400 border border-emerald-500/30 font-semibold">
            {item.con_goce_sueldo ? 'Justificado (C/Goce)' : 'Justificado (S/Goce)'}
          </Badge>
        );
      }
    }

    switch (status) {
      case 'normal':
        return (
          <Badge variant="success" className="text-[10px]">
            Puntual
          </Badge>
        );
      case 'retardo':
        return (
          <Badge variant="warning" className="text-[10px]">
            Retardo ({retardoMinutos}m)
          </Badge>
        );
      case 'falta':
        return (
          <Badge variant="destructive" className="text-[10px]">
            Falta
          </Badge>
        );
      case 'incidencia':
        return (
          <Badge variant="destructive" className="text-[10px] bg-rose-500/10 text-rose-400">
            Incidencia
          </Badge>
        );
      case 'festivo':
        return (
          <Badge variant="default" className="text-[10px] bg-blue-600/15 text-blue-400 border border-blue-500/30">
            Día Festivo
          </Badge>
        );
      case 'festivo_laborado':
        return (
          <Badge variant="default" className="text-[10px] bg-purple-600/15 text-purple-400 border border-purple-500/30">
            Festivo Laborado (3x)
          </Badge>
        );
      case 'dia_libre':
        return (
          <Badge variant="outline" className="text-[10px] text-muted-foreground">
            Día Libre
          </Badge>
        );
      case 'justificado':
        return (
          <Badge variant="info" className="text-[10px]">
            Justificado
          </Badge>
        );
      default:
        return <Badge variant="outline">{status}</Badge>;
    }
  };

  return (
    <div className="rounded-xl border border-border/80 bg-card overflow-hidden shadow-sm">
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead>Fecha</TableHead>
            <TableHead>PIN</TableHead>
            <TableHead>Colaborador</TableHead>
            <TableHead>Turno</TableHead>
            <TableHead>Entrada</TableHead>
            <TableHead>Salida</TableHead>
            <TableHead className="text-center">Horas Efectivas</TableHead>
            <TableHead className="text-center">Comida</TableHead>
            <TableHead className="text-center">Tiempo Extra</TableHead>
            <TableHead className="text-center">Retardo</TableHead>
            <TableHead>Estado</TableHead>
            <TableHead>Observaciones</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {summaries.length === 0 ? (
            <TableRow>
              <TableCell colSpan={12} className="h-32 text-center text-muted-foreground text-xs">
                No hay registros de resumen para los filtros seleccionados.
              </TableCell>
            </TableRow>
          ) : (
            summaries.map(item => (
              <TableRow key={item.id}>
                <TableCell className="font-mono text-xs font-semibold text-foreground">
                  {formatDate(item.fecha)}
                </TableCell>
                <TableCell className="font-mono text-xs text-muted-foreground">
                  {item.employee_pin}
                </TableCell>
                <TableCell className="font-semibold text-foreground text-xs">
                  {item.employee_name}
                </TableCell>
                <TableCell className="text-xs text-muted-foreground">
                  {item.shift_name}
                </TableCell>
                <TableCell className="font-mono text-xs">
                  {item.entrada ? formatTime(item.entrada) : <span className="text-muted-foreground/50">—</span>}
                </TableCell>
                <TableCell className="font-mono text-xs">
                  {item.salida ? (
                    <span className="flex items-center gap-1">
                      {formatTime(item.salida)}
                      {item.salida_automatica_aplicada && (
                        <span className="text-[9px] font-mono px-1 py-0.2 rounded bg-primary/10 text-primary border border-primary/20 flex items-center gap-0.5" title="Salida automática de turno">
                          <LogOut className="h-2.5 w-2.5" />
                          Auto
                        </span>
                      )}
                    </span>
                  ) : (
                    <span className="text-muted-foreground/50">—</span>
                  )}
                </TableCell>

                <TableCell className="text-center font-mono text-xs font-bold text-foreground">
                  {(Number(item.horas_trabajadas) || 0) > 0 ? `${(Number(item.horas_trabajadas) || 0).toFixed(2)}h` : '—'}
                </TableCell>

                <TableCell className="text-center font-mono text-xs text-muted-foreground">
                  {(Number(item.horas_comida) || 0) > 0 ? (
                    <span className="flex items-center justify-center gap-1">
                      <Utensils className="h-3 w-3 text-amber-400" />
                      {Number(item.horas_comida).toFixed(2)}h
                    </span>
                  ) : (
                    '—'
                  )}
                </TableCell>

                <TableCell className="text-center font-mono text-xs">
                  {(Number(item.horas_extra) || 0) > 0 ? (
                    <span className="text-amber-400 font-bold flex items-center justify-center gap-0.5">
                      <Sparkles className="h-3 w-3 text-amber-400" />
                      +{(Number(item.horas_extra) || 0).toFixed(2)}h
                      {item.horas_extra_dobles && Number(item.horas_extra_dobles) > 0 && (
                        <span className="text-[9px] text-emerald-400 font-sans ml-0.5">(doble)</span>
                      )}
                      {item.horas_extra_triples && Number(item.horas_extra_triples) > 0 && (
                        <span className="text-[9px] text-rose-400 font-sans ml-0.5">(triple)</span>
                      )}
                    </span>
                  ) : (
                    <span className="text-muted-foreground/40">—</span>
                  )}
                </TableCell>

                <TableCell className="text-center font-mono text-xs">
                  {item.retardo_minutos > 0 ? (
                    <span className="text-amber-400 font-bold">+{item.retardo_minutos} min</span>
                  ) : (
                    <span className="text-muted-foreground/60">0 min</span>
                  )}
                </TableCell>
                <TableCell>
                  {getStatusBadge(item)}
                </TableCell>
                <TableCell className="text-xs text-muted-foreground max-w-[200px] truncate" title={item.notes || ''}>
                  {item.notes || '—'}
                </TableCell>
              </TableRow>
            ))
          )}
        </TableBody>
      </Table>
    </div>
  );
};
