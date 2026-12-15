import React from 'react';
import { Clock, Users, Utensils, LogOut, Edit3, Coffee, CalendarDays } from 'lucide-react';
import {
  Table,
  TableHeader,
  TableBody,
  TableHead,
  TableRow,
  TableCell,
} from '@/components/ui/table';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import type { Shift } from '@/types';
import { hm } from '@/lib/utils';
import { DIAS } from '@/api/labor';

interface ShiftTableProps {
  shifts: Shift[];
  onEdit?: (shift: Shift) => void;
  onEditDays?: (shift: Shift) => void;
}

/** Horario: uno solo si todos los días son iguales; si no, "Varía por día". */
function horarios(shift: Shift): string {
  const set = new Set((shift.dias || []).map(d => `${d.hora_entrada.substring(0, 5)} - ${d.hora_salida.substring(0, 5)}`));
  if (set.size === 0) return 'Sin horario';
  return set.size === 1 ? [...set][0] : 'Varía por día';
}

function pausas(shift: Shift, tipo: 'comida' | 'descanso'): string {
  const set = new Set(
    (shift.dias || []).map(d => {
      const min = tipo === 'comida' ? d.minutos_comida : d.minutos_descanso;
      const desc = tipo === 'comida' ? d.comida_descontable : d.descanso_descontable;
      return min ? `${min} min${desc ? '' : ' (pagado)'}` : 'Sin';
    }),
  );
  return set.size === 1 ? [...set][0] : 'Varía por día';
}

export const ShiftTable: React.FC<ShiftTableProps> = ({ shifts, onEdit, onEditDays }) => {
  return (
    <div className="rounded-xl border border-border/80 bg-card overflow-hidden shadow-sm">
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead>Nombre del Turno</TableHead>
            <TableHead>Horario Laboral</TableHead>
            <TableHead>Comida / Descanso</TableHead>
            <TableHead>Jornada semanal</TableHead>
            <TableHead>Salida Automática</TableHead>
            <TableHead>Tolerancia</TableHead>
            <TableHead>Días de la Semana</TableHead>
            <TableHead className="text-center">Asignados</TableHead>
            <TableHead>Estado</TableHead>
            <TableHead className="text-right">Acciones</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {shifts.map(shift => (
            <TableRow key={shift.id}>
              <TableCell className="font-semibold text-foreground text-sm">
                {shift.nombre}
              </TableCell>

              <TableCell className="font-mono text-xs">
                <span className="flex items-center gap-1.5 font-bold text-foreground">
                  <Clock className="h-3.5 w-3.5 text-primary" />
                  {horarios(shift)}
                </span>
              </TableCell>

              <TableCell className="font-mono text-xs">
                <span className="flex flex-col gap-0.5 text-foreground">
                  <span className="flex items-center gap-1.5">
                    <Utensils className="h-3.5 w-3.5 text-amber-400" />
                    {pausas(shift, 'comida')}
                  </span>
                  <span className="flex items-center gap-1.5 text-muted-foreground">
                    <Coffee className="h-3.5 w-3.5 text-amber-500" />
                    {pausas(shift, 'descanso')}
                  </span>
                </span>
              </TableCell>

              <TableCell className="font-mono text-xs font-bold">
                {hm(shift.efectivo_semanal_minutos)} h
              </TableCell>

              <TableCell>
                {shift.salida_automatica ? (
                  <Badge variant="success" className="text-[10px] flex items-center gap-1 w-fit">
                    <LogOut className="h-3 w-3" />
                    Automática
                  </Badge>
                ) : (
                  <Badge variant="outline" className="text-[10px] text-muted-foreground w-fit">
                    Manual
                  </Badge>
                )}
              </TableCell>

              <TableCell className="text-xs">
                <Badge variant="success" className="text-[11px] font-mono">
                  +{shift.tolerancia_minutos}m
                </Badge>
              </TableCell>

              <TableCell>
                <div className="flex items-center space-x-1">
                  {[1, 2, 3, 4, 5, 6, 7].map(d => {
                    const active = shift.dias_laborales.includes(d);
                    return (
                      <span
                        key={d}
                        className={`inline-flex items-center justify-center h-5 w-7 rounded text-[10px] font-bold ${
                          active
                            ? 'bg-primary/15 text-primary border border-primary/30'
                            : 'bg-muted/40 text-muted-foreground/50'
                        }`}
                      >
                        {DIAS[d].substring(0, 3)}
                      </span>
                    );
                  })}
                </div>
              </TableCell>

              <TableCell className="text-center font-mono text-xs font-bold text-foreground">
                <span className="flex items-center justify-center gap-1">
                  <Users className="h-3.5 w-3.5 text-muted-foreground" />
                  {shift.assigned_employees_count || 0}
                </span>
              </TableCell>

              <TableCell>
                {shift.is_active ? (
                  <Badge variant="online" className="text-[10px]">
                    Activo
                  </Badge>
                ) : (
                  <Badge variant="offline" className="text-[10px]">
                    Inactivo
                  </Badge>
                )}
              </TableCell>

              <TableCell className="text-right">
                <div className="flex justify-end gap-1">
                {onEditDays && (
                  <Button
                    variant="ghost"
                    size="sm"
                    onClick={() => onEditDays(shift)}
                    className="h-7 px-2 text-xs flex items-center gap-1 hover:bg-muted"
                    title="Horario por día y cumplimiento de jornada máxima"
                  >
                    <CalendarDays className="h-3.5 w-3.5" />
                    Por día
                  </Button>
                )}
                {onEdit && (
                  <Button
                    variant="ghost"
                    size="sm"
                    onClick={() => onEdit(shift)}
                    className="h-7 px-2 text-xs flex items-center gap-1 hover:bg-muted"
                  >
                    <Edit3 className="h-3.5 w-3.5" />
                    Editar
                  </Button>
                )}
                </div>
              </TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </div>
  );
};
