import { Terminal, Clock, RefreshCw, CheckCircle2, Ban, ShieldCheck } from 'lucide-react';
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
import { PermissionGate } from '@/components/common/PermissionGate';
import type { Device } from '@/types';

interface DeviceTableProps {
  devices: Device[];
  onOpenCommands: (device: Device) => void;
  onAuthorize?: (device: Device) => void;
  onBlock?: (device: Device) => void;
  onUnblock?: (device: Device) => void;
  onRefresh?: () => void;
}

export const DeviceTable: React.FC<DeviceTableProps> = ({
  devices,
  onOpenCommands,
  onAuthorize,
  onBlock,
  onUnblock,
  onRefresh,
}) => {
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
            {devices.map(dev => {
              const isPending = dev.authorization_status === 'pending';
              const isBlocked = dev.authorization_status === 'blocked';

              return (
                <TableRow key={dev.id} className={isBlocked ? 'bg-rose-950/10' : isPending ? 'bg-amber-950/10' : ''}>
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
                    <DeviceStatusBadge status={dev.status} authStatus={dev.authorization_status} />
                  </TableCell>
                  <TableCell className="text-right">
                    <div className="flex items-center justify-end gap-1.5">
                      {isPending && onAuthorize && (
                        <PermissionGate section="devices" action="update">
                          <Button
                            size="sm"
                            onClick={() => onAuthorize(dev)}
                            className="h-7 px-2 text-xs bg-emerald-600 hover:bg-emerald-500 text-white flex items-center gap-1 shadow-sm"
                            title="Autorizar terminal y permitir conexión al ADMS"
                          >
                            <CheckCircle2 className="h-3 w-3" />
                            Autorizar
                          </Button>
                          {onBlock && (
                            <Button
                              size="sm"
                              variant="outline"
                              onClick={() => onBlock(dev)}
                              className="h-7 px-2 text-xs border-rose-500/40 text-rose-400 hover:bg-rose-500/10 flex items-center gap-1"
                              title="Rechazar a Lista Negra permanentemente"
                            >
                              <Ban className="h-3 w-3" />
                              Rechazar
                            </Button>
                          )}
                        </PermissionGate>
                      )}

                      {isBlocked && onUnblock && (
                        <PermissionGate section="devices" action="update">
                          <Button
                            size="sm"
                            onClick={() => onUnblock(dev)}
                            className="h-7 px-2 text-xs bg-emerald-600 hover:bg-emerald-500 text-white flex items-center gap-1"
                            title="Sacar de lista negra y reautorizar"
                          >
                            <ShieldCheck className="h-3 w-3" />
                            Desbloquear
                          </Button>
                        </PermissionGate>
                      )}

                      {!isPending && !isBlocked && (
                        <PermissionGate section="devices" action="update">
                          <Button
                            size="sm"
                            variant="outline"
                            onClick={() => onOpenCommands(dev)}
                            className="h-7 text-xs border-border/80 hover:border-primary/40 hover:text-primary"
                          >
                            <Terminal className="h-3 w-3 mr-1" />
                            Comandos
                          </Button>
                          {onBlock && (
                            <Button
                              size="icon"
                              variant="ghost"
                              onClick={() => onBlock(dev)}
                              className="h-7 w-7 text-muted-foreground hover:text-rose-400 hover:bg-rose-500/10"
                              title="Bloquear a Lista Negra"
                            >
                              <Ban className="h-3.5 w-3.5" />
                            </Button>
                          )}
                        </PermissionGate>
                      )}
                    </div>
                  </TableCell>
                </TableRow>
              );
            })}
          </TableBody>
        </Table>
      </div>
    </div>
  );
};
