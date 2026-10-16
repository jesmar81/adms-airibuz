import { Fingerprint, CreditCard, KeyRound, Clock, MapPin, CheckCircle2, AlertCircle, ShieldAlert } from 'lucide-react';
import { formatTime, cn } from '@/lib/utils';
import { Badge } from '@/components/ui/badge';
import { Avatar, AvatarImage, AvatarFallback } from '@/components/ui/avatar';
import type { AttendancePunch } from '@/types';

interface AttendanceCardProps {
  punch: AttendancePunch;
  isNew?: boolean;
}

export const AttendanceCard: React.FC<AttendanceCardProps> = ({ punch, isNew = false }) => {
  const isEntry = punch.status === 0;
  const isLate = punch.punctuality_status === 'late';
  const timeFormatted = formatTime(punch.punch_time);

  const getVerifyIcon = () => {
    if (punch.is_manual) {
      return <span title="Checada Manual con Auditoría"><ShieldAlert className="h-3.5 w-3.5 text-amber-400" /></span>;
    }
    switch (punch.verify_mode) {
      case 1:
        return <span title="Sensor SilkID Biométrico"><Fingerprint className="h-3.5 w-3.5 text-primary" /></span>;
      case 3:
        return <span title="Tarjeta RFID"><CreditCard className="h-3.5 w-3.5 text-sky-400" /></span>;
      default:
        return <span title="Código / Contraseña"><KeyRound className="h-3.5 w-3.5 text-amber-400" /></span>;
    }
  };

  const getInitials = (name: string) => {
    const parts = name.trim().split(' ');
    if (parts.length >= 2) {
      return (parts[0][0] + parts[1][0]).toUpperCase();
    }
    return name.substring(0, 2).toUpperCase();
  };

  return (
    <div
      className={cn(
        'group relative flex items-center justify-between rounded-xl border border-border/80 bg-card/80 p-4 shadow-sm transition-all duration-300 hover:border-primary/40 hover:shadow-md backdrop-blur-sm',
        isNew && 'border-primary/60 bg-primary/[0.03] animate-slide-down'
      )}
    >
      {/* Left: Avatar & Employee Identity */}
      <div className="flex items-center space-x-3.5">
        <div className="relative">
          <Avatar className="h-11 w-11 border-2 border-border/80 shadow-inner">
            {punch.avatar_url ? (
              <AvatarImage src={punch.avatar_url} alt={punch.employee_name} />
            ) : null}
            <AvatarFallback className="bg-gradient-to-tr from-muted to-muted/80 text-foreground font-bold text-xs">
              {getInitials(punch.employee_name)}
            </AvatarFallback>
          </Avatar>
          <div className="absolute -bottom-1 -right-1 rounded-full bg-card p-0.5 border border-border/70 shadow-sm">
            {getVerifyIcon()}
          </div>
        </div>

        <div className="flex flex-col">
          <div className="flex items-center space-x-2">
            <h4 className="text-sm font-semibold tracking-tight text-foreground group-hover:text-primary transition-colors">
              {punch.employee_name}
            </h4>
            <span className="font-mono text-[10px] text-muted-foreground px-1.5 py-0.5 rounded bg-muted/60 border border-border/50">
              PIN {punch.pin}
            </span>
            {punch.is_manual && (
              <Badge
                variant="outline"
                className="text-[10px] bg-amber-500/10 text-amber-400 border-amber-500/30 flex items-center gap-1 font-semibold"
                title={punch.manual_reason ? `Motivo: ${punch.manual_reason}` : undefined}
              >
                <ShieldAlert className="h-3 w-3 text-amber-400" />
                Manual {punch.operator ? `• ${punch.operator}` : ''}
              </Badge>
            )}
          </div>

          <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-muted-foreground mt-1">
            <span className="flex items-center gap-1 font-mono text-[11px]">
              <Clock className="h-3 w-3 text-muted-foreground" />
              {timeFormatted}
            </span>
            <span className="flex items-center gap-1 text-[11px] truncate max-w-[200px]">
              <MapPin className="h-3 w-3 text-muted-foreground shrink-0" />
              {punch.is_manual ? 'Consola Web ADMS' : punch.device_alias}
            </span>
            {punch.is_manual && punch.manual_reason && (
              <span className="text-[11px] text-amber-300/80 italic font-medium">
                "{punch.manual_reason}"
              </span>
            )}
          </div>
        </div>
      </div>

      {/* Right: Status Badges & Punctuality */}
      <div className="flex items-center space-x-3">
        {/* Punch Type (Entrada / Salida) */}
        <Badge
          variant={isEntry ? 'default' : 'secondary'}
          className={cn(
            'text-[11px] font-semibold uppercase tracking-wider px-2.5 py-1',
            isEntry
              ? 'bg-blue-600/15 text-blue-400 border border-blue-500/30'
              : 'bg-zinc-600/15 text-zinc-300 border border-zinc-500/30'
          )}
        >
          {punch.status_label}
        </Badge>

        {/* Punctuality Indicator */}
        {isLate ? (
          <Badge variant="warning" className="text-[11px] font-medium flex items-center gap-1">
            <AlertCircle className="h-3 w-3" />
            Retardo
          </Badge>
        ) : isEntry ? (
          <Badge variant="success" className="text-[11px] font-medium flex items-center gap-1">
            <CheckCircle2 className="h-3 w-3" />
            Puntual
          </Badge>
        ) : null}
      </div>
    </div>
  );
};
