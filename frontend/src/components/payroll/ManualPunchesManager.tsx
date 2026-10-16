import React, { useState, useEffect } from 'react';
import {
  FileEdit,
  Trash2,
  Calendar,
  Search,
  RefreshCw,
  Plus,
  ShieldCheck,
  ShieldAlert,
  Clock,
  MapPin,
  Fingerprint,
} from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import {
  Table,
  TableHeader,
  TableBody,
  TableHead,
  TableRow,
  TableCell,
} from '@/components/ui/table';
import { getAttendances, deletePunch } from '@/api/attendances';
import { ManualPunchModal } from '@/components/live/ManualPunchModal';
import { formatTime } from '@/lib/utils';
import type { AttendancePunch } from '@/types';

export const ManualPunchesManager: React.FC = () => {
  const [punches, setPunches] = useState<AttendancePunch[]>([]);
  const [totalCount, setTotalCount] = useState(0);
  const [loading, setLoading] = useState(false);
  const [pinSearch, setPinSearch] = useState('');
  const [startDate, setStartDate] = useState(() => {
    const d = new Date();
    d.setDate(d.getDate() - 7);
    return d.toISOString().slice(0, 10);
  });
  const [endDate, setEndDate] = useState(() => new Date().toISOString().slice(0, 10));
  const [isManualModalOpen, setIsManualModalOpen] = useState(false);
  const [notification, setNotification] = useState<{ text: string; type: 'success' | 'error' } | null>(null);

  const loadPunches = async () => {
    setLoading(true);
    try {
      const res = await getAttendances({
        start_date: startDate,
        end_date: endDate,
        pin: pinSearch.trim() || undefined,
        limit: 100,
      });
      setPunches(res.items);
      setTotalCount(res.total);
    } catch (err: any) {
      setNotification({ text: err.message || 'Error al cargar checadas', type: 'error' });
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadPunches();
  }, [startDate, endDate]);

  const handleSearch = (e: React.FormEvent) => {
    e.preventDefault();
    loadPunches();
  };

  const handleDelete = async (punch: AttendancePunch) => {
    const confirmMsg = `¿Está seguro de eliminar la checada de ${punch.employee_name} (${punch.punch_time})?\nEsta acción recalculará la jornada en la pre-nómina.`;
    if (!window.confirm(confirmMsg)) return;

    try {
      await deletePunch(punch.id);
      setNotification({ text: 'Checada eliminada y pre-nómina recalculada.', type: 'success' });
      await loadPunches();
    } catch (err: any) {
      setNotification({ text: err.message || 'Error al eliminar checada', type: 'error' });
    }
  };

  return (
    <div className="space-y-5">
      {/* Toast Notification */}
      {notification && (
        <div
          className={`rounded-xl border p-3 text-xs flex items-center justify-between animate-slide-down ${
            notification.type === 'success'
              ? 'border-emerald-500/30 bg-emerald-500/10 text-emerald-400'
              : 'border-rose-500/30 bg-rose-500/10 text-rose-400'
          }`}
        >
          <span>{notification.text}</span>
          <button onClick={() => setNotification(null)} className="text-xs font-bold underline">
            Cerrar
          </button>
        </div>
      )}

      {/* Header & Controls */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <div className="flex items-center space-x-2.5">
            <FileEdit className="h-5 w-5 text-amber-400" />
            <h2 className="text-xl font-bold tracking-tight text-foreground">
              Auditoría de Checadas & Registros Manuales
            </h2>
          </div>
          <p className="text-xs text-muted-foreground mt-1">
            Supervisión, corrección de omisiones y auditoría de registros de asistencia
          </p>
        </div>

        <Button
          onClick={() => setIsManualModalOpen(true)}
          className="h-9 text-xs font-medium bg-amber-600 hover:bg-amber-500 text-white flex items-center gap-1.5 shadow-md shadow-amber-600/20"
        >
          <Plus className="h-4 w-4" />
          <span>+ Nueva Checada Manual</span>
        </Button>
      </div>

      {/* Filter Bar */}
      <form onSubmit={handleSearch} className="flex flex-wrap items-center gap-3 rounded-xl border border-border/70 bg-card/60 p-4">
        <div className="flex items-center space-x-2">
          <Calendar className="h-4 w-4 text-muted-foreground" />
          <span className="text-xs font-semibold text-foreground">Rango:</span>
          <input
            type="date"
            value={startDate}
            onChange={e => setStartDate(e.target.value)}
            className="rounded-lg border border-border/80 bg-background px-2.5 py-1 text-xs text-foreground font-mono focus:border-primary focus:outline-none"
          />
          <span className="text-xs text-muted-foreground">a</span>
          <input
            type="date"
            value={endDate}
            onChange={e => setEndDate(e.target.value)}
            className="rounded-lg border border-border/80 bg-background px-2.5 py-1 text-xs text-foreground font-mono focus:border-primary focus:outline-none"
          />
        </div>

        <div className="flex items-center space-x-2">
          <Search className="h-4 w-4 text-muted-foreground" />
          <input
            type="text"
            placeholder="Filtrar por PIN..."
            value={pinSearch}
            onChange={e => setPinSearch(e.target.value)}
            className="w-36 rounded-lg border border-border/80 bg-background px-2.5 py-1 text-xs text-foreground focus:border-primary focus:outline-none"
          />
        </div>

        <Button type="submit" variant="secondary" size="sm" className="h-8 text-xs font-medium">
          Filtrar
        </Button>

        <Button
          type="button"
          variant="ghost"
          size="icon"
          onClick={loadPunches}
          className="h-8 w-8 text-muted-foreground hover:text-foreground ml-auto"
        >
          <RefreshCw className={`h-4 w-4 ${loading ? 'animate-spin' : ''}`} />
        </Button>
      </form>

      {/* Punches Table */}
      <div className="rounded-2xl border border-border/80 bg-card overflow-hidden shadow-sm">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Fecha / Hora</TableHead>
              <TableHead>PIN</TableHead>
              <TableHead>Colaborador</TableHead>
              <TableHead>Tipo de Evento</TableHead>
              <TableHead>Dispositivo / Origen</TableHead>
              <TableHead>Auditoría / Motivo</TableHead>
              <TableHead className="text-right">Acciones</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {loading ? (
              <TableRow>
                <TableCell colSpan={7} className="h-32 text-center text-xs text-muted-foreground">
                  <div className="flex items-center justify-center space-x-2">
                    <RefreshCw className="h-4 w-4 animate-spin text-primary" />
                    <span>Consultando registros de auditoría...</span>
                  </div>
                </TableCell>
              </TableRow>
            ) : punches.length === 0 ? (
              <TableRow>
                <TableCell colSpan={7} className="h-32 text-center text-xs text-muted-foreground">
                  No se encontraron checadas en el rango seleccionado.
                </TableCell>
              </TableRow>
            ) : (
              punches.map(punch => (
                <TableRow key={punch.id} className="hover:bg-muted/40 font-mono text-xs">
                  <TableCell className="text-foreground font-semibold">
                    <div className="flex items-center gap-1.5">
                      <Clock className="h-3.5 w-3.5 text-muted-foreground shrink-0" />
                      <span>{punch.punch_time.replace('T', ' ').slice(0, 19)}</span>
                    </div>
                  </TableCell>
                  <TableCell className="text-foreground">{punch.pin}</TableCell>
                  <TableCell className="font-sans font-medium text-foreground">
                    {punch.employee_name}
                  </TableCell>
                  <TableCell>
                    <Badge
                      variant="outline"
                      className={`text-[10px] uppercase font-semibold ${
                        punch.status === 0
                          ? 'border-blue-500/40 text-blue-400 bg-blue-500/10'
                          : punch.status === 1
                          ? 'border-zinc-500/40 text-zinc-300 bg-zinc-500/10'
                          : 'border-amber-500/40 text-amber-400 bg-amber-500/10'
                      }`}
                    >
                      {punch.status_label}
                    </Badge>
                  </TableCell>
                  <TableCell className="text-muted-foreground font-sans text-[11px]">
                    <div className="flex items-center gap-1">
                      <MapPin className="h-3 w-3 shrink-0" />
                      <span>{punch.is_manual ? 'Consola Web ADMS' : punch.device_alias}</span>
                    </div>
                  </TableCell>
                  <TableCell className="font-sans">
                    {punch.is_manual ? (
                      <div className="space-y-0.5">
                        <Badge
                          variant="outline"
                          className="text-[10px] bg-amber-500/10 text-amber-400 border-amber-500/30 flex items-center gap-1 font-semibold w-fit"
                        >
                          <ShieldAlert className="h-3 w-3 text-amber-400" />
                          Manual • {punch.operator || 'Supervisor'}
                        </Badge>
                        {punch.manual_reason && (
                          <div className="text-[10px] text-muted-foreground italic">
                            "{punch.manual_reason}"
                          </div>
                        )}
                      </div>
                    ) : (
                      <Badge variant="outline" className="text-[10px] text-muted-foreground flex items-center gap-1 w-fit">
                        <ShieldCheck className="h-3 w-3 text-emerald-400" />
                        Automático SilkFP
                      </Badge>
                    )}
                  </TableCell>
                  <TableCell className="text-right">
                    <Button
                      variant="ghost"
                      size="icon"
                      onClick={() => handleDelete(punch)}
                      className="h-7 w-7 text-muted-foreground hover:text-rose-400"
                      title="Eliminar checada y recalcular"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </Button>
                  </TableCell>
                </TableRow>
              ))
            )}
          </TableBody>
        </Table>
      </div>

      <ManualPunchModal
        isOpen={isManualModalOpen}
        onClose={() => setIsManualModalOpen(false)}
        onSuccess={() => {
          setNotification({ text: 'Checada manual registrada y pre-nómina recalculada.', type: 'success' });
          loadPunches();
        }}
      />
    </div>
  );
};
