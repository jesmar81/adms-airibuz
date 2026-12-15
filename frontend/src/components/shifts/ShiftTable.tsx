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

interface ShiftTableProps {
  shifts: Shift[];
  onEdit?: (shift: Shift) => void;
  onEditDays?: (shift: Shift) => void;
}

const DAY_LABELS: Record<number, string> = {
  1: 'Lun',
  2: 'Mar',
  3: 'Mié',
  4: 'Jue',
  5: 'Vie',
  6: 'Sáb',
  7: 'Dom',
};

export const ShiftTable: React.FC<ShiftTableProps> = ({ shifts, onEdit, onEditDays }) => {
  return (
    <div className="rounded-xl border border-border/80 bg-card overflow-hidden shadow-sm">
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead>Nombre del Turno</TableHead>
            <TableHead>Horario Laboral</TableHead>
            <TableHead>Horario de Comida</TableHead>
            <TableHead>Picnic / Descanso</TableHead>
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
                  {shift.hora_entrada.substring(0, 5)} - {shift.hora_salida.substring(0, 5)}
                </span>
              </TableCell>

              <TableCell className="font-mono text-xs">
                {shift.hora_inicio_comida && shift.hora_fin_comida ? (
                  <span className="flex items-center gap-1.5 text-foreground">
                    <Utensils className="h-3.5 w-3.5 text-amber-400" />
                    {shift.hora_inicio_comida.substring(0, 5)} - {shift.hora_fin_comida.substring(0, 5)}
                    <span className="text-[10px] text-muted-foreground font-sans">({shift.minutos_comida || 60}m)</span>
                  </span>
                ) : (
                  <span className="text-muted-foreground/60 text-[11px] flex items-center gap-1">
                    <Utensils className="h-3 w-3" />
                    {shift.minutos_comida ? `${shift.minutos_comida} min` : 'No asignado'}
                  </span>
                )}
              </TableCell>

              <TableCell className="font-mono text-xs">
                {shift.hora_inicio_picnic && shift.hora_fin_picnic ? (
                  <span className="flex items-center gap-1.5 text-foreground">
                    <Coffee className="h-3.5 w-3.5 text-amber-500" />
                    {shift.hora_inicio_picnic.substring(0, 5)} - {shift.hora_fin_picnic.substring(0, 5)}
                    <span className="text-[10px] text-muted-foreground font-sans">({shift.minutos_picnic || 10}m)</span>
                  </span>
                ) : (
                  <span className="text-muted-foreground/60 text-[11px] flex items-center gap-1">
                    <Coffee className="h-3 w-3" />
                    {shift.minutos_picnic ? `${shift.minutos_picnic} min` : '11:00-11:10'}
                  </span>
                )}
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
                        {DAY_LABELS[d]}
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
