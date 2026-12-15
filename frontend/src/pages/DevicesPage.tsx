import React, { useState, useEffect } from 'react';
import { Cpu, RefreshCw, Terminal, LayoutGrid, List, ShieldAlert, ShieldCheck, Ban, CheckCircle2 } from 'lucide-react';
import { DeviceHardwareCard } from '@/components/devices/DeviceHardwareCard';
import { DeviceTable } from '@/components/devices/DeviceTable';
import { DeviceCommandModal } from '@/components/devices/DeviceCommandModal';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import { getDevices, authorizeDevice, blockDevice, unblockDevice } from '@/api/devices';
import type { Device } from '@/types';

export const DevicesPage: React.FC = () => {
  const [devices, setDevices] = useState<Device[]>([]);
  const [selectedDevice, setSelectedDevice] = useState<Device | null>(null);
  const [commandModalOpen, setCommandModalOpen] = useState(false);
  const [viewMode, setViewMode] = useState<'grid' | 'table'>('grid');
  const [filterTab, setFilterTab] = useState<'all' | 'authorized' | 'pending' | 'blocked'>('all');
  const [isLoading, setIsLoading] = useState(false);

  const fetchDevices = async () => {
    setIsLoading(true);
    try {
      const data = await getDevices();
      setDevices(data);
    } finally {
      setIsLoading(false);
    }
  };

  useEffect(() => {
    fetchDevices();
    const interval = setInterval(fetchDevices, 10000);
    return () => clearInterval(interval);
  }, []);

  const handleOpenCommands = (device: Device) => {
    setSelectedDevice(device);
    setCommandModalOpen(true);
  };

  const handleAuthorize = async (dev: Device) => {
    try {
      await authorizeDevice(dev.id);
      await fetchDevices();
    } catch (err: any) {
      alert(err.message || 'Error autorizando terminal');
    }
  };

  const handleBlock = async (dev: Device) => {
    const reason = window.prompt(
      `¿Estás seguro de enviar la terminal ${dev.alias || dev.sn} a la LISTA NEGRA?\nNo podrá volver a conectarse a menos que la desbloquees manualmente.\n\nIngresa el motivo de bloqueo:`,
      'Dispositivo no autorizado / Sospecha de manipulación'
    );
    if (reason !== null) {
      try {
        await blockDevice(dev.id, reason);
        await fetchDevices();
      } catch (err: any) {
        alert(err.message || 'Error bloqueando terminal');
      }
    }
  };

  const handleUnblock = async (dev: Device) => {
    if (window.confirm(`¿Deseas sacar al reloj ${dev.alias || dev.sn} de la lista negra y permitir su conexión?`)) {
      try {
        await unblockDevice(dev.id);
        await fetchDevices();
      } catch (err: any) {
        alert(err.message || 'Error desbloqueando terminal');
      }
    }
  };

  const onlineCount = devices.filter(d => d.status === 'online').length;
  const pendingCount = devices.filter(d => d.authorization_status === 'pending').length;
  const blockedCount = devices.filter(d => d.authorization_status === 'blocked').length;
  const authorizedCount = devices.filter(d => (d.authorization_status || 'authorized') === 'authorized').length;

  const filteredDevices = devices.filter(d => {
    if (filterTab === 'pending') return d.authorization_status === 'pending';
    if (filterTab === 'blocked') return d.authorization_status === 'blocked';
    if (filterTab === 'authorized') return (d.authorization_status || 'authorized') === 'authorized';
    return true;
  });

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <div className="flex items-center space-x-2.5">
            <Cpu className="h-5 w-5 text-primary" />
            <h1 className="text-2xl font-bold tracking-tight text-foreground">
              Terminales ZKTeco SilkFP-100TA
            </h1>
          </div>
          <p className="text-xs text-muted-foreground mt-1">
            Control de hardware biométrico, telemetría de red y despacho de comandos PUSH
          </p>
        </div>

        <div className="flex items-center space-x-2">
          {/* View Toggle */}
          <div className="flex items-center rounded-lg border border-border/80 bg-muted/40 p-0.5">
            <button
              onClick={() => setViewMode('grid')}
              className={`p-1.5 rounded text-xs transition-colors ${
                viewMode === 'grid' ? 'bg-background text-foreground shadow-sm' : 'text-muted-foreground hover:text-foreground'
              }`}
              title="Vista cuadrícula"
            >
              <LayoutGrid className="h-4 w-4" />
            </button>
            <button
              onClick={() => setViewMode('table')}
              className={`p-1.5 rounded text-xs transition-colors ${
                viewMode === 'table' ? 'bg-background text-foreground shadow-sm' : 'text-muted-foreground hover:text-foreground'
              }`}
              title="Vista tabla"
            >
              <List className="h-4 w-4" />
            </button>
          </div>

          <Button
            variant="outline"
            size="sm"
            onClick={fetchDevices}
            disabled={isLoading}
            className="h-8 text-xs flex items-center gap-1.5"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${isLoading ? 'animate-spin' : ''}`} />
            Actualizar
          </Button>
        </div>
      </div>

      {/* Quarantine Alert Banner */}
      {pendingCount > 0 && (
        <div className="rounded-xl p-3 text-xs border bg-amber-500/10 text-amber-300 border-amber-500/30 flex items-center justify-between">
          <div className="flex items-center gap-2">
            <ShieldAlert className="h-4 w-4 text-amber-400 shrink-0" />
            <span>
              <strong>¡Atención de Seguridad!</strong> Se detectaron <strong>{pendingCount}</strong> reloj(es) checador(es) en <strong>Cuarentena</strong>. Debes autorizarlos para que puedan procesar checadas o rechazarlos a Lista Negra.
            </span>
          </div>
          <Button
            size="sm"
            variant="outline"
            onClick={() => setFilterTab('pending')}
            className="h-7 text-xs border-amber-500/40 text-amber-300 hover:bg-amber-500/20"
          >
            Ver Cuarentena ({pendingCount})
          </Button>
        </div>
      )}

      {/* Overview Status Bar & Filter Tabs */}
      <div className="flex flex-col gap-3 rounded-xl border border-border/80 bg-card/60 p-4 backdrop-blur-md">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center space-x-4">
            <div className="flex items-center space-x-2">
              <span className="text-xs text-muted-foreground">Total Relojes:</span>
              <span className="font-mono text-sm font-bold text-foreground">{devices.length}</span>
            </div>
            <div className="flex items-center space-x-2">
              <span className="text-xs text-muted-foreground">Autorizados:</span>
              <span className="font-mono text-sm font-bold text-emerald-400">{authorizedCount}</span>
            </div>
            <div className="flex items-center space-x-2">
              <span className="text-xs text-muted-foreground">En Línea:</span>
              <span className="font-mono text-sm font-bold text-sky-400">{onlineCount}</span>
            </div>
            <div className="flex items-center space-x-2">
              <span className="text-xs text-muted-foreground">Cuarentena:</span>
              <span className={`font-mono text-sm font-bold ${pendingCount > 0 ? 'text-amber-400 font-extrabold' : 'text-muted-foreground'}`}>
                {pendingCount}
              </span>
            </div>
            <div className="flex items-center space-x-2">
              <span className="text-xs text-muted-foreground">Lista Negra:</span>
              <span className={`font-mono text-sm font-bold ${blockedCount > 0 ? 'text-rose-400 font-extrabold' : 'text-muted-foreground'}`}>
                {blockedCount}
              </span>
            </div>
          </div>

          <div className="text-[11px] text-muted-foreground font-mono">
            Watchdog Celery: <strong className="text-foreground">90s timeout</strong>
          </div>
        </div>

        {/* Filter Pills */}
        <div className="flex items-center gap-2 pt-2 border-t border-border/60">
          <button
            onClick={() => setFilterTab('all')}
            className={`px-3 py-1 rounded-md text-xs font-medium transition-colors ${
              filterTab === 'all'
                ? 'bg-primary text-primary-foreground font-semibold shadow-sm'
                : 'bg-muted/40 text-muted-foreground hover:text-foreground'
            }`}
          >
            Todos ({devices.length})
          </button>
          <button
            onClick={() => setFilterTab('authorized')}
            className={`px-3 py-1 rounded-md text-xs font-medium transition-colors ${
              filterTab === 'authorized'
                ? 'bg-emerald-600 text-white font-semibold shadow-sm'
                : 'bg-muted/40 text-muted-foreground hover:text-foreground'
            }`}
          >
            Autorizados ({authorizedCount})
          </button>
          <button
            onClick={() => setFilterTab('pending')}
            className={`px-3 py-1 rounded-md text-xs font-medium transition-colors ${
              filterTab === 'pending'
                ? 'bg-amber-600 text-white font-semibold shadow-sm'
                : 'bg-muted/40 text-muted-foreground hover:text-foreground'
            }`}
          >
            En Cuarentena ({pendingCount})
          </button>
          <button
            onClick={() => setFilterTab('blocked')}
            className={`px-3 py-1 rounded-md text-xs font-medium transition-colors ${
              filterTab === 'blocked'
                ? 'bg-rose-600 text-white font-semibold shadow-sm'
                : 'bg-muted/40 text-muted-foreground hover:text-foreground'
            }`}
          >
            Lista Negra ({blockedCount})
          </button>
        </div>
      </div>

      {/* Grid or Table Layout */}
      {viewMode === 'grid' ? (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-5">
          {filteredDevices.length === 0 ? (
            <div className="col-span-full py-12 text-center text-xs text-muted-foreground border rounded-xl bg-card/40">
              No se encontraron terminales con el filtro seleccionado ({filterTab}).
            </div>
          ) : (
            filteredDevices.map(device => (
              <DeviceHardwareCard
                key={device.id}
                device={device}
                onOpenCommands={handleOpenCommands}
                onAuthorize={handleAuthorize}
                onBlock={handleBlock}
                onUnblock={handleUnblock}
              />
            ))
          )}
        </div>
      ) : (
        <DeviceTable
          devices={filteredDevices}
          onOpenCommands={handleOpenCommands}
          onAuthorize={handleAuthorize}
          onBlock={handleBlock}
          onUnblock={handleUnblock}
          onRefresh={fetchDevices}
        />
      )}

      {/* Interactive Command Dispatch Modal */}
      <DeviceCommandModal
        device={selectedDevice}
        open={commandModalOpen}
        onClose={() => {
          setCommandModalOpen(false);
          setSelectedDevice(null);
        }}
      />
    </div>
  );
};
