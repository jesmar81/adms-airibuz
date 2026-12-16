import React, { useState, useEffect } from 'react';
import { Moon, Sun, Bell, BellOff, Wifi, WifiOff, LogOut, User, ShieldCheck } from 'lucide-react';
import { useTheme } from '@/hooks/useTheme';
import { useAuth } from '@/hooks/useAuth';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Avatar, AvatarFallback } from '@/components/ui/avatar';
import {
  DropdownMenu,
  DropdownMenuTrigger,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
} from '@/components/ui/dropdown-menu';

interface HeaderProps {
  wsStatus: 'connecting' | 'connected' | 'disconnected';
  soundEnabled?: boolean;
  onToggleSound?: () => void;
  activeDevicesCount?: number;
}

export const Header: React.FC<HeaderProps> = ({
  wsStatus,
  soundEnabled = false,
  onToggleSound,
  activeDevicesCount = 1,
}) => {
  const { theme, toggleTheme } = useTheme();
  const { user, logout } = useAuth();
  const [timeStr, setTimeStr] = useState('');
  const [dateStr, setDateStr] = useState('');

  // Real-time enterprise digital clock with seconds
  useEffect(() => {
    const updateTime = () => {
      const now = new Date();
      setTimeStr(
        now.toLocaleTimeString('es-MX', {
          hour: '2-digit',
          minute: '2-digit',
          second: '2-digit',
          hour12: false,
          timeZone: 'America/Mexico_City',
        })
      );
      setDateStr(
        now.toLocaleDateString('es-MX', {
          weekday: 'short',
          day: 'numeric',
          month: 'short',
          year: 'numeric',
          timeZone: 'America/Mexico_City',
        })
      );
    };

    updateTime();
    const timer = setInterval(updateTime, 1000);
    return () => clearInterval(timer);
  }, []);

  return (
    <header className="sticky top-0 z-30 flex h-16 w-full items-center justify-between border-b border-border/70 bg-card/80 px-6 backdrop-blur-md">
      {/* Left: System Status & Live Digital Clock */}
      <div className="flex items-center space-x-3">
        {/* Terminal Física SilkFP Status */}
        {activeDevicesCount > 0 ? (
          <Badge variant="online" className="py-1 px-2.5 flex items-center gap-1.5 bg-emerald-500/15 text-emerald-400 border border-emerald-500/30">
            <span className="relative flex h-2 w-2">
              <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-emerald-400 opacity-75"></span>
              <span className="relative inline-flex rounded-full h-2 w-2 bg-emerald-500"></span>
            </span>
            <span className="font-mono text-[11px] font-semibold uppercase tracking-wider">
              RELOJ: EN LÍNEA ({activeDevicesCount})
            </span>
          </Badge>
        ) : (
          <Badge variant="warning" className="py-1 px-2.5 flex items-center gap-1.5 bg-amber-500/15 text-amber-400 border border-amber-500/30">
            <WifiOff className="h-3 w-3" />
            <span className="font-mono text-[11px] uppercase tracking-wider">RELOJ: DESCONECTADO</span>
          </Badge>
        )}

        {/* WebSocket Real-time Push Status */}
        {wsStatus === 'connected' ? (
          <Badge variant="outline" className="py-1 px-2 hidden md:inline-flex border-emerald-500/30 text-emerald-400 bg-emerald-500/5">
            <span className="font-mono text-[10px] uppercase tracking-wider">PUSH LIVE</span>
          </Badge>
        ) : (
          <Badge variant="outline" className="py-1 px-2 hidden md:inline-flex border-amber-500/30 text-amber-400 bg-amber-500/5">
            <span className="font-mono text-[10px] uppercase tracking-wider">
              {wsStatus === 'connecting' ? 'WS CONECTANDO...' : 'WS RECONECTANDO'}
            </span>
          </Badge>
        )}

        <div className="hidden sm:flex items-center space-x-2 border-l border-border/60 pl-4">
          <div className="flex flex-col">
            <span className="font-mono text-sm font-semibold tracking-wider text-foreground">
              {timeStr} <span className="text-[10px] text-muted-foreground font-sans">Hora del centro (UTC-6)</span>
            </span>
            <span className="text-[11px] text-muted-foreground capitalize">{dateStr}</span>
          </div>
        </div>
      </div>

      {/* Right: Actions, Theme, Sound & Profile */}
      <div className="flex items-center space-x-3">
        {/* Sound Chime Toggle */}
        {onToggleSound && (
          <Button
            variant="ghost"
            size="icon"
            onClick={onToggleSound}
            title={soundEnabled ? 'Silenciar campanada en vivo' : 'Activar campanada en vivo'}
            className="text-muted-foreground hover:text-foreground"
          >
            {soundEnabled ? <Bell className="h-4 w-4 text-emerald-400" /> : <BellOff className="h-4 w-4" />}
          </Button>
        )}

        {/* Theme Switcher */}
        <Button
          variant="ghost"
          size="icon"
          onClick={toggleTheme}
          title={theme === 'dark' ? 'Cambiar a modo claro' : 'Cambiar a modo oscuro'}
          className="text-muted-foreground hover:text-foreground"
        >
          {theme === 'dark' ? <Sun className="h-4 w-4 text-amber-400" /> : <Moon className="h-4 w-4" />}
        </Button>

        {/* User Profile Menu */}
        <DropdownMenu>
          <DropdownMenuTrigger>
            <div className="flex items-center space-x-2.5 rounded-full p-1 transition-all hover:bg-muted/50 cursor-pointer">
              <Avatar className="h-8 w-8 border-primary/30">
                <AvatarFallback className="bg-primary/10 text-primary text-xs font-bold">
                  {user?.full_name ? user.full_name.substring(0, 2).toUpperCase() : 'AD'}
                </AvatarFallback>
              </Avatar>
              <div className="hidden md:flex flex-col text-left pr-1">
                <span className="text-xs font-semibold text-foreground leading-tight">
                  {user?.full_name || 'Admin'}
                </span>
                <span className="text-[10px] text-muted-foreground flex items-center gap-1">
                  <ShieldCheck className="h-2.5 w-2.5 text-emerald-400" />
                  {user?.is_superadmin ? 'Superadmin' : (user?.role ? user.role.toUpperCase() : 'Usuario')}
                </span>
              </div>
            </div>
          </DropdownMenuTrigger>
          <DropdownMenuContent align="right">
            <DropdownMenuLabel>
              <div className="flex flex-col">
                <span className="font-semibold text-foreground">{user?.full_name}</span>
                <span className="text-[11px] text-muted-foreground font-normal">{user?.username}</span>
              </div>
            </DropdownMenuLabel>
            <DropdownMenuSeparator />
            <DropdownMenuItem>
              <User className="mr-2 h-3.5 w-3.5" />
              <span>Mi Perfil</span>
            </DropdownMenuItem>
            <DropdownMenuItem>
              <Wifi className="mr-2 h-3.5 w-3.5" />
              <span>Diagnóstico de Red</span>
            </DropdownMenuItem>
            <DropdownMenuSeparator />
            <DropdownMenuItem onClick={logout} destructive>
              <LogOut className="mr-2 h-3.5 w-3.5" />
              <span>Cerrar Sesión</span>
            </DropdownMenuItem>
          </DropdownMenuContent>
        </DropdownMenu>
      </div>
    </header>
  );
};
