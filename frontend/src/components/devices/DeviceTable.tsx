import React from 'react';
import { Terminal, Clock, RefreshCw } from 'lucide-react';
import {
  Table,
  TableHeader,
  TableBody,
  TableHead,
  TableRow,
  TableCell,
} from '@/components/ui/table';
import { Button } from '@/components/ui/button';
import { DeviceStatusBadge } from './DeviceStatusBadge';
import { formatTime } from '@/lib/utils';
import type { Device } from '@/types';

interface DeviceTableProps {
  devices: Device[];
  onOpenCommands: (device: Device) => void;
  onRefresh?: () => void;
}

export const DeviceTable: React.FC<DeviceTableProps> = ({ devices, onOpenCommands, onRefresh }) => {
  return (
    <div className="space-y-4">
      <div className="rounded-xl border border-border/80 bg-card overflow-hidden shadow-sm">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Terminal / Alias</TableHead>
              <TableHead>Número de Serie</TableHead>
              <TableHead>IP / Red</TableHead>
              <TableHead>Firmware & Push</TableHead>
              <TableHead className="text-center">Usuarios / Huellas</TableHead>
              <TableHead className="text-center">Transacciones</TableHead>
              <TableHead>Último Sondeo</TableHead>
              <TableHead>Estado</TableHead>
              <TableHead className="text-right">Acciones</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {devices.map(dev => (
              <TableRow key={dev.id}>
                <TableCell className="font-semibold text-foreground">
                  <div className="flex flex-col">
                    <span>{dev.alias}</span>
                    <span className="text-[10px] text-muted-foreground font-normal">{dev.device_name}</span>
                  </div>
                </TableCell>
                <TableCell className="font-mono text-xs text-muted-foreground">{dev.sn}</TableCell>
                <TableCell className="font-mono text-xs">{dev.ip_address}</TableCell>
                <TableCell className="text-xs">
                  <div className="flex flex-col">
                    <span className="font-mono text-[11px]">{dev.firmware}</span>
                    <span className="text-[10px] text-muted-foreground font-mono">PUSH v{dev.pushver}</span>
                  </div>
                </TableCell>
                <TableCell className="text-center font-mono text-xs">
                  <span className="font-bold text-foreground">{dev.user_count}</span>
                  <span className="text-muted-foreground"> / </span>
                  <span className="text-emerald-400">{dev.fp_count}</span>
                </TableCell>
                <TableCell className="text-center font-mono text-xs font-bold text-sky-400">
                  {dev.txn_count.toLocaleString()}
                </TableCell>
                <TableCell className="text-xs text-muted-foreground font-mono">
                  {formatTime(dev.last_seen)}
                </TableCell>
                <TableCell>
                  <DeviceStatusBadge status={dev.status} />
                </TableCell>
                <TableCell className="text-right">
                  <Button
                    size="sm"
                    variant="outline"
                    onClick={() => onOpenCommands(dev)}
                    className="h-7 text-xs border-border/80 hover:border-primary/40 hover:text-primary"
                  >
                    <Terminal className="h-3 w-3 mr-1" />
                    Comandos
                  </Button>
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </div>
    </div>
  );
};
