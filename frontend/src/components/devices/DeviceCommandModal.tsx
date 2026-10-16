import React, { useState, useEffect } from 'react';
import {
  RotateCcw,
  Info,
  Clock,
  Trash2,
  Send,
  CheckCircle2,
  Clock3,
  AlertTriangle,
  Loader2,
  Terminal,
} from 'lucide-react';
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription } from '@/components/ui/dialog';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Badge } from '@/components/ui/badge';
import { sendDeviceCommand, getDeviceCommands } from '@/api/devices';
import type { Device, DeviceCommand } from '@/types';
import { formatTime } from '@/lib/utils';

interface DeviceCommandModalProps {
  device: Device | null;
  open: boolean;
  onClose: () => void;
}

export const DeviceCommandModal: React.FC<DeviceCommandModalProps> = ({ device, open, onClose }) => {
  const [commands, setCommands] = useState<DeviceCommand[]>([]);
  const [customCommand, setCustomCommand] = useState('');
  const [isSending, setIsSending] = useState(false);

  const fetchCommands = async () => {
    if (!device) return;
    const res = await getDeviceCommands(device.id);
    setCommands(res);
  };

  useEffect(() => {
    if (open && device) {
      fetchCommands();
      const interval = setInterval(fetchCommands, 2500);
      return () => clearInterval(interval);
    }
  }, [open, device]);

  if (!device) return null;

  const handleSendCommand = async (cmdType: string, params?: string) => {
    setIsSending(true);
    try {
      await sendDeviceCommand(device.id, cmdType, params);
      setCustomCommand('');
      await fetchCommands();
    } finally {
      setIsSending(false);
    }
  };

  const getStatusBadge = (state: DeviceCommand['state'], returnCode: number | null) => {
    switch (state) {
      case 'confirmed':
        return returnCode === 0 ? (
          <Badge variant="success" className="text-[10px] flex items-center gap-1 font-mono">
            <CheckCircle2 className="h-3 w-3" />
            RETURN 0 (OK)
          </Badge>
        ) : (
          <Badge variant="destructive" className="text-[10px] flex items-center gap-1 font-mono">
            <AlertTriangle className="h-3 w-3" />
            RETURN {returnCode}
          </Badge>
        );
      case 'sent':
        return (
          <Badge variant="info" className="text-[10px] flex items-center gap-1 font-mono">
            <Loader2 className="h-3 w-3 animate-spin" />
            ENVIADO
          </Badge>
        );
      default:
        return (
          <Badge variant="warning" className="text-[10px] flex items-center gap-1 font-mono">
            <Clock3 className="h-3 w-3" />
            PENDIENTE
          </Badge>
        );
    }
  };

  return (
    <Dialog open={open} onOpenChange={isOpen => !isOpen && onClose()}>
      <DialogContent className="max-w-2xl">
        <DialogHeader>
          <div className="flex items-center space-x-2">
            <Terminal className="h-5 w-5 text-primary" />
            <DialogTitle>Despacho de Comandos ADMS PUSH</DialogTitle>
          </div>
          <DialogDescription>
            Terminal: <strong className="text-foreground">{device.alias}</strong> (SN: {device.sn} - {device.ip_address})
          </DialogDescription>
        </DialogHeader>

        {/* Quick Action Commands */}
        <div className="space-y-4">
          <div>
            <label className="text-xs font-semibold text-muted-foreground uppercase tracking-wider mb-2 block">
              Comandos Rápidos Validados
            </label>
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
              <Button
                variant="outline"
                size="sm"
                onClick={() => handleSendCommand('REBOOT')}
                disabled={isSending}
                className="flex items-center gap-2 h-10 border-border/80 hover:bg-muted/80 justify-start px-3"
              >
                <RotateCcw className="h-3.5 w-3.5 text-amber-400" />
                <div className="text-left">
                  <div className="text-xs font-semibold">Reiniciar</div>
                  <div className="text-[10px] text-muted-foreground font-mono">REBOOT</div>
                </div>
              </Button>

              <Button
                variant="outline"
                size="sm"
                onClick={() => handleSendCommand('INFO')}
                disabled={isSending}
                className="flex items-center gap-2 h-10 border-border/80 hover:bg-muted/80 justify-start px-3"
              >
                <Info className="h-3.5 w-3.5 text-sky-400" />
                <div className="text-left">
                  <div className="text-xs font-semibold">Auditar Hardware</div>
                  <div className="text-[10px] text-muted-foreground font-mono">INFO</div>
                </div>
              </Button>

              <Button
                variant="outline"
                size="sm"
                onClick={() => handleSendCommand('SYNC_TIME')}
                disabled={isSending}
                className="flex items-center gap-2 h-10 border-border/80 hover:bg-muted/80 justify-start px-3"
              >
                <Clock className="h-3.5 w-3.5 text-emerald-400" />
                <div className="text-left">
                  <div className="text-xs font-semibold">Sincronizar Hora</div>
                  <div className="text-[10px] text-muted-foreground font-mono">SET OPTIONS</div>
                </div>
              </Button>

              <Button
                variant="outline"
                size="sm"
                onClick={() => handleSendCommand('CLEAR LOG')}
                disabled={isSending}
                className="flex items-center gap-2 h-10 border-border/80 hover:bg-rose-500/10 justify-start px-3 text-rose-400 hover:text-rose-300"
              >
                <Trash2 className="h-3.5 w-3.5" />
                <div className="text-left">
                  <div className="text-xs font-semibold">Limpiar Logs</div>
                  <div className="text-[10px] text-muted-foreground font-mono">CLEAR LOG</div>
                </div>
              </Button>
            </div>
          </div>

          {/* Custom Command Input */}
          <div>
            <label className="text-xs font-semibold text-muted-foreground uppercase tracking-wider mb-1.5 block">
              Comando Personalizado
            </label>
            <div className="flex space-x-2">
              <Input
                placeholder="Ej. DATA QUERY USERINFO PIN=27"
                value={customCommand}
                onChange={e => setCustomCommand(e.target.value)}
                className="font-mono text-xs"
              />
              <Button
                size="sm"
                onClick={() => handleSendCommand(customCommand)}
                disabled={isSending || !customCommand.trim()}
                className="px-4"
              >
                <Send className="h-3.5 w-3.5 mr-1" />
                Despachar
              </Button>
            </div>
          </div>

          {/* History Table */}
          <div>
            <div className="flex items-center justify-between mb-2">
              <label className="text-xs font-semibold text-muted-foreground uppercase tracking-wider">
                Historial de Comandos de este Dispositivo
              </label>
              <span className="text-[10px] text-muted-foreground">Actualización continua</span>
            </div>

            <div className="rounded-lg border border-border/80 overflow-hidden max-h-56 overflow-y-auto">
              {commands.length === 0 ? (
                <div className="p-6 text-center text-xs text-muted-foreground">
                  No se han despachado comandos a esta terminal todavía.
                </div>
              ) : (
                <table className="w-full text-left text-xs font-mono">
                  <thead className="bg-muted/60 text-[10px] text-muted-foreground uppercase">
                    <tr>
                      <th className="p-2.5">ID</th>
                      <th className="p-2.5">Comando</th>
                      <th className="p-2.5">Estado</th>
                      <th className="p-2.5">Hora</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border/50">
                    {commands.map(cmd => (
                      <React.Fragment key={cmd.id}>
                        <tr className="hover:bg-muted/30">
                          <td className="p-2.5 font-bold text-foreground">C:{cmd.cmd_id}</td>
                          <td className="p-2.5 truncate max-w-[200px]" title={cmd.cmd_text}>
                            {cmd.cmd_text}
                          </td>
                          <td className="p-2.5">{getStatusBadge(cmd.state, cmd.return_code)}</td>
                          <td className="p-2.5 text-muted-foreground text-[10px]">
                            {formatTime(cmd.confirmed_at || cmd.created_at)}
                          </td>
                        </tr>
                        {cmd.response_payload && (
                          <tr className="bg-muted/15">
                            <td colSpan={4} className="p-2 text-[11px] font-mono border-b border-border/40">
                              <div className="text-[10px] text-muted-foreground mb-1 font-sans">Respuesta del Checador:</div>
                              <pre className="whitespace-pre-wrap break-all bg-background/90 p-2 rounded border border-border/60 text-[10px] text-emerald-400 max-h-28 overflow-y-auto">
                                {cmd.response_payload}
                              </pre>
                            </td>
                          </tr>
                        )}
                      </React.Fragment>
                    ))}
                  </tbody>
                </table>
              )}
            </div>
            <p className="text-[10px] text-muted-foreground mt-2 italic">
              * Nota: ZKTeco opera por sondeo (polling). La terminal consulta la cola cada 3-10 segundos, ejecuta el comando y confirma el resultado.
            </p>
          </div>
        </div>
      </DialogContent>
    </Dialog>
  );
};
