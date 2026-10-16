import React, { useState, useEffect } from 'react';
import { Cpu, RefreshCw, Terminal, LayoutGrid, List } from 'lucide-react';
import { DeviceHardwareCard } from '@/components/devices/DeviceHardwareCard';
import { DeviceTable } from '@/components/devices/DeviceTable';
import { DeviceCommandModal } from '@/components/devices/DeviceCommandModal';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import { getDevices } from '@/api/devices';
import type { Device } from '@/types';

export const DevicesPage: React.FC = () => {
  const [devices, setDevices] = useState<Device[]>([]);
  const [selectedDevice, setSelectedDevice] = useState<Device | null>(null);
  const [commandModalOpen, setCommandModalOpen] = useState(false);
  const [viewMode, setViewMode] = useState<'grid' | 'table'>('grid');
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

  const onlineCount = devices.filter(d => d.status === 'online').length;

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

      {/* Overview Status Bar */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-border/80 bg-card/60 p-4 backdrop-blur-md">
        <div className="flex items-center space-x-4">
          <div className="flex items-center space-x-2">
            <span className="text-xs text-muted-foreground">Total Relojes:</span>
            <span className="font-mono text-sm font-bold text-foreground">{devices.length}</span>
          </div>
          <div className="flex items-center space-x-2">
            <span className="text-xs text-muted-foreground">En Línea:</span>
            <span className="font-mono text-sm font-bold text-emerald-400">{onlineCount}</span>
          </div>
          <div className="flex items-center space-x-2">
            <span className="text-xs text-muted-foreground">Desconectados:</span>
            <span className="font-mono text-sm font-bold text-zinc-400">{devices.length - onlineCount}</span>
          </div>
        </div>

        <div className="text-[11px] text-muted-foreground font-mono">
          Watchdog Celery: <strong className="text-foreground">90s timeout</strong>
        </div>
      </div>

      {/* Grid or Table Layout */}
      {viewMode === 'grid' ? (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-5">
          {devices.map(device => (
            <DeviceHardwareCard
              key={device.id}
              device={device}
              onOpenCommands={handleOpenCommands}
            />
          ))}
        </div>
      ) : (
        <DeviceTable
          devices={devices}
          onOpenCommands={handleOpenCommands}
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
