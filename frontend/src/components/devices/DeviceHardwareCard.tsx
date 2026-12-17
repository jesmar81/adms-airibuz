import { Cpu, Fingerprint, Users, Database, Globe, Wifi, Terminal, CheckCircle2, ShieldAlert, ShieldCheck, Ban } from 'lucide-react';
import { Card, CardHeader, CardTitle, CardContent } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { DeviceStatusBadge } from './DeviceStatusBadge';
import { RecoverPunchesButton } from './RecoverPunchesButton';
import { formatTime, formatDateTime } from '@/lib/utils';
import { PermissionGate } from '@/components/common/PermissionGate';
import type { Device } from '@/types';

interface DeviceHardwareCardProps {
  device: Device;
  onOpenCommands: (device: Device) => void;
  onAuthorize?: (device: Device) => void;
  onBlock?: (device: Device) => void;
  onUnblock?: (device: Device) => void;
}

export const DeviceHardwareCard: React.FC<DeviceHardwareCardProps> = ({
  device,
  onOpenCommands,
  onAuthorize,
  onBlock,
  onUnblock,
}) => {
  const isPending = device.authorization_status === 'pending';
  const isBlocked = device.authorization_status === 'blocked';

  return (
    <Card className={`border backdrop-blur-sm overflow-hidden transition-all shadow-sm ${
      isBlocked
        ? 'border-rose-500/50 bg-rose-950/10'
        : isPending
        ? 'border-amber-500/50 bg-amber-950/10'
        : 'border-border/80 bg-card/80 hover:border-primary/40'
    }`}>
      <CardHeader className="pb-3 border-b border-border/60 bg-muted/20">
        <div className="flex items-center justify-between">
          <div className="flex items-center space-x-2.5">
            <div className={`rounded-lg p-2 border ${
              isBlocked
                ? 'bg-rose-500/10 text-rose-400 border-rose-500/20'
                : isPending
                ? 'bg-amber-500/10 text-amber-400 border-amber-500/20'
                : 'bg-primary/10 text-primary border-primary/20'
            }`}>
              <Cpu className="h-4 w-4" />
            </div>
            <div>
              <CardTitle className="text-sm font-bold text-foreground">{device.alias}</CardTitle>
              <span className="font-mono text-[11px] text-muted-foreground">{device.sn}</span>
            </div>
          </div>
          <DeviceStatusBadge status={device.status} authStatus={device.authorization_status} />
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
            <span className={`block text-[10px] ${device.ip_permitida ? 'text-emerald-400' : 'text-amber-400'}`}>
              {device.ip_permitida ? `IP fija: solo desde ${device.ip_permitida}` : 'Sin IP fija: acepta cualquier IP'}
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

        {(device.rechazos_ip ?? 0) > 0 && (
          <div className="rounded-lg border border-rose-500/40 bg-rose-500/10 p-2 text-[11px] text-rose-300">
            {device.rechazos_ip} intento(s) rechazado(s) con el número de serie de este reloj desde otra IP
            {device.ultimo_rechazo_ip ? ` (último: ${device.ultimo_rechazo_ip}` : ''}
            {device.ultimo_rechazo_at ? `, ${formatDateTime(device.ultimo_rechazo_at)})` : device.ultimo_rechazo_ip ? ')' : ''}.
            Posible suplantación: revise qué equipo tiene esa IP.
          </div>
        )}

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

        {/* Quarantine / Blacklist Status Alerts */}
        {isPending && (
          <div className="rounded-lg bg-amber-500/10 border border-amber-500/30 p-2.5 text-xs text-amber-300 flex items-start gap-2">
            <ShieldAlert className="h-4 w-4 shrink-0 mt-0.5 text-amber-400" />
            <div>
              <p className="font-semibold text-amber-200">Terminal en Cuarentena</p>
              <p className="text-[11px] text-amber-300/80 mt-0.5">
                No procesará checadas hasta que sea autorizada por el administrador.
              </p>
            </div>
          </div>
        )}

        {isBlocked && (
          <div className="rounded-lg bg-rose-500/10 border border-rose-500/30 p-2.5 text-xs text-rose-300 flex items-start gap-2">
            <Ban className="h-4 w-4 shrink-0 mt-0.5 text-rose-400" />
            <div>
              <p className="font-semibold text-rose-200">Dispositivo en Lista Negra</p>
              <p className="text-[11px] text-rose-300/80 mt-0.5">
                {device.blocked_reason || 'Acceso revocado definitivamente.'}
              </p>
            </div>
          </div>
        )}

        {/* Firmware & Action Buttons Footer */}
        <div className="pt-2 border-t border-border/60 flex items-center justify-between text-[11px] text-muted-foreground">
          <div className="flex flex-col">
            <span>Firmware: <strong className="text-foreground font-mono">{device.firmware || '—'}</strong></span>
            <span>PUSH: <strong className="text-foreground font-mono">{device.pushver || 'v2.4.0'}</strong></span>
          </div>

          <div className="flex items-center gap-1.5">
            {isPending && onAuthorize && (
              <PermissionGate section="devices" action="update">
                <Button
                  size="sm"
                  onClick={() => onAuthorize(device)}
                  className="h-8 text-xs bg-emerald-600 hover:bg-emerald-500 text-white flex items-center gap-1 shadow-sm"
                  title="Autorizar terminal y permitir recepción de checadas"
                >
                  <CheckCircle2 className="h-3.5 w-3.5" />
                  Autorizar
                </Button>
                {onBlock && (
                  <Button
                    size="sm"
                    variant="outline"
                    onClick={() => onBlock(device)}
                    className="h-8 text-xs border-rose-500/40 text-rose-400 hover:bg-rose-500/10 flex items-center gap-1"
                    title="Rechazar a Lista Negra permanentemente"
                  >
                    <Ban className="h-3.5 w-3.5" />
                    Rechazar
                  </Button>
                )}
              </PermissionGate>
            )}

            {isBlocked && onUnblock && (
              <PermissionGate section="devices" action="update">
                <Button
                  size="sm"
                  onClick={() => onUnblock(device)}
                  className="h-8 text-xs bg-emerald-600 hover:bg-emerald-500 text-white flex items-center gap-1"
                  title="Sacar de lista negra y reactivar terminal"
                >
                  <ShieldCheck className="h-3.5 w-3.5" />
                  Desbloquear
                </Button>
              </PermissionGate>
            )}

            {!isPending && !isBlocked && (
              <PermissionGate section="devices" action="update">
                <Button
                  size="sm"
                  variant="outline"
                  onClick={() => onOpenCommands(device)}
                  className="h-8 text-xs border-primary/30 text-primary hover:bg-primary/10"
                >
                  <Terminal className="h-3.5 w-3.5 mr-1" />
                  Comandos
                </Button>
                {onBlock && (
                  <Button
                    size="sm"
                    variant="ghost"
                    onClick={() => onBlock(device)}
                    className="h-8 px-2 text-xs text-muted-foreground hover:text-rose-400 hover:bg-rose-500/10"
                    title="Bloquear y mandar a Lista Negra"
                  >
                    <Ban className="h-3.5 w-3.5" />
                  </Button>
                )}
              </PermissionGate>
            )}
          </div>
        </div>
        {!isPending && !isBlocked && (
          <PermissionGate section="devices" action="update">
            <div className="flex justify-end"><RecoverPunchesButton device={device} /></div>
          </PermissionGate>
        )}
      </CardContent>
    </Card>
  );
};
