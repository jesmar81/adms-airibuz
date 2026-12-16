import React, { useEffect, useState } from 'react';
import { Radio, Bell, BellOff, RefreshCw, PlusCircle, Trash2, CheckCircle2, AlertTriangle, LogOut, FileEdit } from 'lucide-react';
import { LiveFeed } from '@/components/live/LiveFeed';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import { ManualPunchModal } from '@/components/live/ManualPunchModal';
import { LiveStatusPanel } from '@/components/live/LiveStatusPanel';
import { AdjustmentsPanel } from '@/components/live/AdjustmentsPanel';
import type { AttendancePunch } from '@/types';

interface LiveAttendancePageProps {
  punches: AttendancePunch[];
  wsStatus: 'connecting' | 'connected' | 'disconnected';
  soundEnabled: boolean;
  onToggleSound: () => void;
  onClear: () => void;
  onReconnect: () => void;
}

export const LiveAttendancePage: React.FC<LiveAttendancePageProps> = ({
  punches,
  wsStatus,
  soundEnabled,
  onToggleSound,
  onClear,
  onReconnect,
}) => {
  const [isManualModalOpen, setIsManualModalOpen] = useState(false);
  const [toastMsg, setToastMsg] = useState<string | null>(null);

  const totalCount = punches.length;
  const onTimeCount = punches.filter(p => p.punctuality_status === 'on_time').length;
  const lateCount = punches.filter(p => p.punctuality_status === 'late').length;
  const exitCount = punches.filter(p => p.status === 1 || p.status === 2).length;

  const [refreshKey, setRefreshKey] = useState(0);
  const showMsg = (m: string) => {
    setToastMsg(m);
    setRefreshKey(k => k + 1);
    setTimeout(() => setToastMsg(null), 6000);
  };
  // Cada checada nueva (WebSocket) refresca el reporte en vivo.
  useEffect(() => {
    if (punches.length) setRefreshKey(k => k + 1);
  }, [punches.length]);

  const handleManualSuccess = () => showMsg('Checada manual registrada y pre-nómina recalculada.');

  return (
    <div className="space-y-6">
      {/* Top Banner: Mission Control Info */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <div className="flex items-center space-x-2.5">
            <Radio className="h-5 w-5 text-emerald-400 animate-pulse" />
            <h1 className="text-2xl font-bold tracking-tight text-foreground">
              Monitor en Vivo (Mission Control)
            </h1>
          </div>
          <p className="text-xs text-muted-foreground mt-1">
            Transmisión en tiempo real vía WebSocket (<span className="font-mono text-foreground">/api/v1/ws/attendances</span>) desde terminales ZKTeco SilkFP-100TA
          </p>
        </div>

        <div className="flex items-center space-x-2">
          <Button
            size="sm"
            onClick={() => setIsManualModalOpen(true)}
            className="h-8 text-xs flex items-center gap-1.5 bg-amber-600 hover:bg-amber-500 text-white shadow-md shadow-amber-600/20 font-medium"
          >
            <FileEdit className="h-3.5 w-3.5" />
            <span>+ Checada Manual</span>
          </Button>

          <Button
            variant="outline"
            size="sm"
            onClick={onToggleSound}
            className="h-8 text-xs flex items-center gap-1.5"
          >
            {soundEnabled ? (
              <>
                <Bell className="h-3.5 w-3.5 text-emerald-400" />
                <span>Campanada Activa</span>
              </>
            ) : (
              <>
                <BellOff className="h-3.5 w-3.5 text-muted-foreground" />
                <span>Silenciado</span>
              </>
            )}
          </Button>

          {wsStatus !== 'connected' && (
            <Button
              variant="outline"
              size="sm"
              onClick={onReconnect}
              className="h-8 text-xs flex items-center gap-1.5 border-amber-500/40 text-amber-400"
            >
              <RefreshCw className="h-3.5 w-3.5" />
              Reconectar WS
            </Button>
          )}
        </div>
      </div>

      {toastMsg && (
        <div className="rounded-xl border border-emerald-500/30 bg-emerald-500/10 p-3 text-xs text-emerald-400 flex items-center justify-between animate-slide-down">
          <span>{toastMsg}</span>
          <button onClick={() => setToastMsg(null)} className="text-xs font-bold underline">
            Cerrar
          </button>
        </div>
      )}

      {/* Quick Counters Ribbon */}
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
        <div className="rounded-xl border border-border/80 bg-card/70 p-3 flex items-center justify-between">
          <div>
            <div className="text-[11px] text-muted-foreground uppercase font-semibold">Eventos en Feed</div>
            <div className="text-xl font-bold font-mono text-foreground">{totalCount}</div>
          </div>
          <div className="h-2 w-2 rounded-full bg-primary" />
        </div>

        <div className="rounded-xl border border-border/80 bg-card/70 p-3 flex items-center justify-between">
          <div>
            <div className="text-[11px] text-muted-foreground uppercase font-semibold">A Tiempo</div>
            <div className="text-xl font-bold font-mono text-emerald-400">{onTimeCount}</div>
          </div>
          <CheckCircle2 className="h-4 w-4 text-emerald-400" />
        </div>

        <div className="rounded-xl border border-border/80 bg-card/70 p-3 flex items-center justify-between">
          <div>
            <div className="text-[11px] text-muted-foreground uppercase font-semibold">Retardos</div>
            <div className="text-xl font-bold font-mono text-amber-400">{lateCount}</div>
          </div>
          <AlertTriangle className="h-4 w-4 text-amber-400" />
        </div>

        <div className="rounded-xl border border-border/80 bg-card/70 p-3 flex items-center justify-between">
          <div>
            <div className="text-[11px] text-muted-foreground uppercase font-semibold">Salidas</div>
            <div className="text-xl font-bold font-mono text-zinc-400">{exitCount}</div>
          </div>
          <LogOut className="h-4 w-4 text-zinc-400" />
        </div>
      </div>

      {/* Asistencia del día: no han llegado, en pausa, no han regresado, regresaron tarde */}
      <LiveStatusPanel refreshKey={refreshKey} onMessage={showMsg} />
      <AdjustmentsPanel refreshKey={refreshKey} onChanged={showMsg} />

      {/* Main Live Feed */}
      <LiveFeed
        punches={punches}
        onClear={onClear}
        wsStatus={wsStatus}
      />

      <ManualPunchModal
        isOpen={isManualModalOpen}
        onClose={() => setIsManualModalOpen(false)}
        onSuccess={handleManualSuccess}
      />
    </div>
  );
};
