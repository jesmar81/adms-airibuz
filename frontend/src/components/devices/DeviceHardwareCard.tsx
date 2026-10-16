import React from 'react';
import { Cpu, Fingerprint, Users, Database, Globe, Wifi, Terminal } from 'lucide-react';
import { Card, CardHeader, CardTitle, CardContent } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { DeviceStatusBadge } from './DeviceStatusBadge';
import { formatTime } from '@/lib/utils';
import type { Device } from '@/types';

interface DeviceHardwareCardProps {
  device: Device;
  onOpenCommands: (device: Device) => void;
}

export const DeviceHardwareCard: React.FC<DeviceHardwareCardProps> = ({ device, onOpenCommands }) => {
  return (
    <Card className="border-border/80 bg-card/80 backdrop-blur-sm overflow-hidden hover:border-primary/40 transition-all shadow-sm">
      <CardHeader className="pb-3 border-b border-border/60 bg-muted/20">
        <div className="flex items-center justify-between">
          <div className="flex items-center space-x-2.5">
            <div className="rounded-lg bg-primary/10 p-2 text-primary border border-primary/20">
              <Cpu className="h-4 w-4" />
            </div>
            <div>
              <CardTitle className="text-sm font-bold text-foreground">{device.alias}</CardTitle>
              <span className="font-mono text-[11px] text-muted-foreground">{device.sn}</span>
            </div>
          </div>
          <DeviceStatusBadge status={device.status} />
        </div>
      </CardHeader>

      <CardContent className="pt-4 space-y-4">
        {/* Network & Firmware Details */}
        <div className="grid grid-cols-2 gap-2 text-xs">
          <div className="rounded-lg bg-muted/40 p-2.5 space-y-1">
            <span className="text-[10px] text-muted-foreground uppercase tracking-wider block">IP Terminal</span>
            <span className="font-mono font-semibold text-foreground flex items-center gap-1">
              <Globe className="h-3 w-3 text-muted-foreground" />
              {device.ip_address}
            </span>
          </div>

          <div className="rounded-lg bg-muted/40 p-2.5 space-y-1">
            <span className="text-[10px] text-muted-foreground uppercase tracking-wider block">MAC Address</span>
            <span className="font-mono font-semibold text-foreground flex items-center gap-1">
              <Wifi className="h-3 w-3 text-muted-foreground" />
              {device.mac}
            </span>
          </div>
        </div>

        {/* Capacity Metrics */}
        <div className="grid grid-cols-3 gap-2 text-center">
          <div className="rounded-lg border border-border/70 p-2">
            <Users className="h-3.5 w-3.5 mx-auto text-primary mb-1" />
            <div className="font-mono text-sm font-bold text-foreground">{device.user_count}</div>
            <div className="text-[10px] text-muted-foreground">Usuarios</div>
          </div>

          <div className="rounded-lg border border-border/70 p-2">
            <Fingerprint className="h-3.5 w-3.5 mx-auto text-emerald-400 mb-1" />
            <div className="font-mono text-sm font-bold text-foreground">{device.fp_count}</div>
            <div className="text-[10px] text-muted-foreground">Huellas</div>
          </div>

          <div className="rounded-lg border border-border/70 p-2">
            <Database className="h-3.5 w-3.5 mx-auto text-sky-400 mb-1" />
            <div className="font-mono text-sm font-bold text-foreground">{device.txn_count}</div>
            <div className="text-[10px] text-muted-foreground">Checadas</div>
          </div>
        </div>

        {/* Firmware & Protocol Footer */}
        <div className="pt-2 border-t border-border/60 flex items-center justify-between text-[11px] text-muted-foreground">
          <div className="flex flex-col">
            <span>Firmware: <strong className="text-foreground font-mono">{device.firmware}</strong></span>
            <span>PUSH Ver: <strong className="text-foreground font-mono">{device.pushver}</strong></span>
          </div>

          <Button
            size="sm"
            variant="outline"
            onClick={() => onOpenCommands(device)}
            className="h-8 text-xs border-primary/30 text-primary hover:bg-primary/10"
          >
            <Terminal className="h-3.5 w-3.5 mr-1" />
            Comandos
          </Button>
        </div>
      </CardContent>
    </Card>
  );
};
