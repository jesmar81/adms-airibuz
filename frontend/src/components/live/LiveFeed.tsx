import React, { useState, useMemo } from 'react';
import { Radio, Search, Trash2, PlusCircle, Filter } from 'lucide-react';
import { AttendanceCard } from './AttendanceCard';
import { SearchInput } from '@/components/ui/input';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import type { AttendancePunch } from '@/types';

interface LiveFeedProps {
  punches: AttendancePunch[];
  onClear?: () => void;
  wsStatus: 'connecting' | 'connected' | 'disconnected';
}

export const LiveFeed: React.FC<LiveFeedProps> = ({
  punches,
  onClear,
  wsStatus,
}) => {
  const [searchTerm, setSearchTerm] = useState('');
  const [filterType, setFilterType] = useState<'all' | 'entries' | 'exits' | 'late'>('all');

  const filteredPunches = useMemo(() => {
    return punches.filter(p => {
      const matchesSearch =
        p.employee_name.toLowerCase().includes(searchTerm.toLowerCase()) ||
        p.pin.includes(searchTerm);

      if (!matchesSearch) return false;

      if (filterType === 'entries') return p.status === 0;
      if (filterType === 'exits') return p.status === 1 || p.status === 2;
      if (filterType === 'late') return p.punctuality_status === 'late';
      return true;
    });
  }, [punches, searchTerm, filterType]);

  return (
    <div className="space-y-4">
      {/* Control Bar: Filters, Search & Action Buttons */}
      <div className="flex flex-col sm:flex-row items-stretch sm:items-center justify-between gap-3 rounded-xl border border-border/70 bg-card/60 p-4 backdrop-blur-md">
        <div className="flex items-center space-x-3">
          <div className="flex items-center space-x-2">
            <Radio className="h-4 w-4 text-emerald-400 animate-pulse" />
            <h3 className="text-sm font-semibold text-foreground">
              Monitor de Transacciones
            </h3>
          </div>
          <Badge variant="outline" className="font-mono text-xs">
            {filteredPunches.length} eventos
          </Badge>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {/* Search Bar */}
          <div className="w-48 sm:w-56">
            <SearchInput
              placeholder="Buscar por PIN o nombre..."
              value={searchTerm}
              onChange={e => setSearchTerm(e.target.value)}
              className="h-8 text-xs"
            />
          </div>

          {/* Quick Filter Tabs */}
          <div className="flex items-center rounded-md border border-border/80 bg-muted/30 p-0.5">
            <button
              onClick={() => setFilterType('all')}
              className={`px-2.5 py-1 text-xs font-medium rounded transition-all ${
                filterType === 'all' ? 'bg-background text-foreground shadow-sm' : 'text-muted-foreground hover:text-foreground'
              }`}
            >
              Todos
            </button>
            <button
              onClick={() => setFilterType('entries')}
              className={`px-2.5 py-1 text-xs font-medium rounded transition-all ${
                filterType === 'entries' ? 'bg-background text-foreground shadow-sm' : 'text-muted-foreground hover:text-foreground'
              }`}
            >
              Entradas
            </button>
            <button
              onClick={() => setFilterType('exits')}
              className={`px-2.5 py-1 text-xs font-medium rounded transition-all ${
                filterType === 'exits' ? 'bg-background text-foreground shadow-sm' : 'text-muted-foreground hover:text-foreground'
              }`}
            >
              Salidas
            </button>
            <button
              onClick={() => setFilterType('late')}
              className={`px-2.5 py-1 text-xs font-medium rounded transition-all ${
                filterType === 'late' ? 'bg-amber-500/20 text-amber-400 font-semibold' : 'text-muted-foreground hover:text-foreground'
              }`}
            >
              Retardos
            </button>
          </div>


          {/* Clear feed */}
          {onClear && punches.length > 0 && (
            <Button
              variant="ghost"
              size="icon"
              onClick={onClear}
              className="h-8 w-8 text-muted-foreground hover:text-rose-400"
              title="Limpiar monitor de checadas"
            >
              <Trash2 className="h-4 w-4" />
            </Button>
          )}
        </div>
      </div>

      {/* Events List */}
      {filteredPunches.length === 0 ? (
        <div className="flex flex-col items-center justify-center rounded-xl border border-dashed border-border/80 p-12 text-center bg-card/30">
          <div className="rounded-full bg-muted/40 p-3 text-muted-foreground mb-3">
            <Filter className="h-6 w-6" />
          </div>
          <h4 className="text-sm font-medium text-foreground">No hay checadas que coincidan</h4>
          <p className="text-xs text-muted-foreground mt-1 max-w-sm">
            Esperando transmisiones HTTP PUSH desde los terminales ZKTeco SilkFP-100TA o ajusta tus filtros de búsqueda.
          </p>
        </div>
      ) : (
        <div className="space-y-2.5">
          {filteredPunches.map((punch, index) => (
            <AttendanceCard key={punch.id} punch={punch} isNew={index === 0} />
          ))}
        </div>
      )}
    </div>
  );
};
