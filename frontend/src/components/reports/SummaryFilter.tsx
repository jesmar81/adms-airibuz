import React from 'react';
import { Calendar, Search, RefreshCw, Filter } from 'lucide-react';
import { Input } from '@/components/ui/input';
import { Button } from '@/components/ui/button';
import type { SummaryStatus } from '@/types';

interface SummaryFilterProps {
  startDate: string;
  endDate: string;
  pin: string;
  status: SummaryStatus | 'all';
  onStartDateChange: (val: string) => void;
  onEndDateChange: (val: string) => void;
  onPinChange: (val: string) => void;
  onStatusChange: (val: SummaryStatus | 'all') => void;
  onRecalculate: () => void;
  isRecalculating?: boolean;
}

export const SummaryFilter: React.FC<SummaryFilterProps> = ({
  startDate,
  endDate,
  pin,
  status,
  onStartDateChange,
  onEndDateChange,
  onPinChange,
  onStatusChange,
  onRecalculate,
  isRecalculating = false,
}) => {
  return (
    <div className="rounded-xl border border-border/70 bg-card/60 p-4 backdrop-blur-md space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-3">
        {/* Filters Group */}
        <div className="flex flex-wrap items-center gap-3">
          {/* Date Range Picker */}
          <div className="flex items-center space-x-2">
            <div className="flex items-center space-x-1.5 text-xs text-muted-foreground">
              <Calendar className="h-3.5 w-3.5" />
              <span>Desde:</span>
            </div>
            <Input
              type="date"
              value={startDate}
              onChange={e => onStartDateChange(e.target.value)}
              className="h-8 w-36 text-xs font-mono"
            />
          </div>

          <div className="flex items-center space-x-2">
            <span className="text-xs text-muted-foreground">Hasta:</span>
            <Input
              type="date"
              value={endDate}
              onChange={e => onEndDateChange(e.target.value)}
              className="h-8 w-36 text-xs font-mono"
            />
          </div>

          {/* Search by PIN / Employee */}
          <div className="w-44">
            <Input
              placeholder="Filtrar por PIN..."
              value={pin}
              onChange={e => onPinChange(e.target.value)}
              className="h-8 text-xs font-mono"
            />
          </div>

          {/* Status Dropdown */}
          <div>
            <select
              value={status}
              onChange={e => onStatusChange(e.target.value as SummaryStatus | 'all')}
              className="h-8 rounded-md border border-input bg-card px-2 text-xs font-medium text-foreground cursor-pointer focus:outline-none focus:ring-1 focus:ring-primary"
            >
              <option value="all">Todos los Estados</option>
              <option value="normal">Normal / Puntual</option>
              <option value="retardo">Retardo</option>
              <option value="falta">Falta</option>
              <option value="incidencia">Incidencia</option>
              <option value="dia_libre">Día Libre</option>
              <option value="justificado">Justificado</option>
            </select>
          </div>
        </div>

        {/* Recalculate Button */}
        <Button
          variant="outline"
          size="sm"
          onClick={onRecalculate}
          disabled={isRecalculating}
          className="h-8 text-xs border-amber-500/30 text-amber-400 hover:bg-amber-500/10 flex items-center gap-1.5"
          title="Ejecutar recalculo masivo en motor Celery"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${isRecalculating ? 'animate-spin' : ''}`} />
          {isRecalculating ? 'Recalculando...' : 'Recalcular Rango'}
        </Button>
      </div>
    </div>
  );
};
