import React, { useState, useEffect } from 'react';
import {
  LayoutDashboard,
  Radio,
  Cpu,
  Users,
  CalendarClock,
  FileSpreadsheet,
  Fingerprint,
  ChevronRight,
  Server,
  PanelLeftClose,
  PanelLeftOpen,
  ShieldCheck,
  Scale,
} from 'lucide-react';
import { cn } from '@/lib/utils';
import { Badge } from '@/components/ui/badge';
import { useAuth } from '@/context/AuthContext';

export type NavPage = 'dashboard' | 'live' | 'devices' | 'employees' | 'schedules' | 'reports' | 'compliance' | 'security';

interface SidebarProps {
  currentPage: NavPage;
  onSelectPage: (page: NavPage) => void;
  liveCount?: number;
  activeDevicesCount?: number;
  isCollapsed?: boolean;
  onToggleCollapse?: () => void;
}

export const Sidebar: React.FC<SidebarProps> = ({
  currentPage,
  onSelectPage,
  liveCount = 0,
  activeDevicesCount = 1,
  isCollapsed: controlledCollapsed,
  onToggleCollapse: controlledToggle,
}) => {
  // Internal fallback if not controlled
  const [internalCollapsed, setInternalCollapsed] = useState<boolean>(() => {
    return localStorage.getItem('adms_sidebar_collapsed') === 'true';
  });

  const isCollapsed = controlledCollapsed !== undefined ? controlledCollapsed : internalCollapsed;

  const toggleCollapse = () => {
    if (controlledToggle) {
      controlledToggle();
    } else {
      setInternalCollapsed(prev => {
        const next = !prev;
        localStorage.setItem('adms_sidebar_collapsed', String(next));
        return next;
      });
    }
  };

  // Keyboard shortcut Ctrl+B or Cmd+B to toggle sidebar
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'b') {
        e.preventDefault();
        toggleCollapse();
      }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [controlledToggle]);

  const navItems = [
    {
      id: 'dashboard' as NavPage,
      label: 'Panel General',
      icon: LayoutDashboard,
      badge: null,
    },
    {
      id: 'live' as NavPage,
      label: 'Feed en Vivo',
      icon: Radio,
      badge: (
        <span className="flex items-center gap-1 text-[10px] font-bold text-emerald-400 bg-emerald-500/10 px-1.5 py-0.5 rounded-full border border-emerald-500/20">
          <span className="h-1.5 w-1.5 rounded-full bg-emerald-400 animate-pulse" />
          LIVE
        </span>
      ),
      dotIndicator: (
        <span className="absolute top-1.5 right-1.5 h-2 w-2 rounded-full bg-emerald-400 animate-pulse ring-2 ring-card" />
      ),
    },
    {
      id: 'devices' as NavPage,
      label: 'Terminales SilkFP',
      icon: Cpu,
      badge: (
        <Badge
          variant={activeDevicesCount > 0 ? 'online' : 'secondary'}
          className="text-[10px] px-1.5 py-0 h-4 border-border/80"
        >
          {activeDevicesCount} {activeDevicesCount === 1 ? 'reloj' : 'relojes'}
        </Badge>
      ),
      dotIndicator: (
        <span className="absolute top-1 right-1 flex h-4 min-w-4 items-center justify-center rounded-full bg-primary text-[9px] font-bold text-white px-1 shadow-sm">
          {activeDevicesCount}
        </span>
      ),
    },
    {
      id: 'employees' as NavPage,
      label: 'Personal & Biometría',
      icon: Users,
      badge: null,
      dotIndicator: null,
    },
    {
      id: 'schedules' as NavPage,
      label: 'Turnos & Tolerancias',
      icon: CalendarClock,
      badge: null,
      dotIndicator: null,
    },
    {
      id: 'reports' as NavPage,
      label: 'Cierres de Nómina & Pre-nómina',
      icon: FileSpreadsheet,
      badge: null,
      dotIndicator: null,
    },
    {
      id: 'compliance' as NavPage,
      section: 'attendance',
      label: 'Cumplimiento LFT & Nómina',
      icon: Scale,
      badge: null,
      dotIndicator: null,
    },
    {
      id: 'security' as NavPage,
      label: 'Seguridad & Accesos',
      icon: ShieldCheck,
      badge: null,
      dotIndicator: null,
    },
  ];

  const { can } = useAuth();
  const visibleNavItems = navItems.filter(item => can((item as { section?: string }).section ?? item.id, 'read'));

  return (
    <aside
      className={cn(
        'relative flex flex-col border-r border-border/70 bg-card/70 backdrop-blur-xl h-screen select-none transition-all duration-300 ease-in-out shrink-0 z-30',
        isCollapsed ? 'w-[72px]' : 'w-64'
      )}
    >
      {/* Brand Header */}
      <div
        className={cn(
          'flex items-center h-16 border-b border-border/70 transition-all duration-300',
          isCollapsed ? 'justify-center px-2' : 'justify-between px-5'
        )}
      >
        <div className="flex items-center space-x-3 overflow-hidden">
          <div
            onClick={isCollapsed ? toggleCollapse : undefined}
            title={isCollapsed ? 'Expandir menú lateral (Ctrl+B)' : 'ADMS Airibuz'}
            className={cn(
              'flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-primary to-blue-600 shadow-md shadow-primary/20 text-white transition-transform',
              isCollapsed && 'cursor-pointer hover:scale-105'
            )}
          >
            <Fingerprint className="h-5 w-5" />
          </div>

          {!isCollapsed && (
            <div className="flex flex-col min-w-0 animate-fade-in">
              <span className="font-bold text-sm tracking-tight text-foreground flex items-center gap-1.5 truncate">
                ADMS AIRIBUZ
                <span className="text-[9px] font-mono font-medium px-1.5 py-0.2 rounded bg-primary/10 text-primary border border-primary/20">
                  v2.2
                </span>
              </span>
              <span className="text-[11px] text-muted-foreground font-mono truncate">SilkFP-100TA Core</span>
            </div>
          )}
        </div>

        {/* Top Toggle Button when Expanded */}
        {!isCollapsed && (
          <button
            onClick={toggleCollapse}
            title="Colapsar menú lateral (Ctrl+B)"
            className="rounded-lg p-1.5 text-muted-foreground hover:bg-muted/70 hover:text-foreground transition-colors"
          >
            <PanelLeftClose className="h-4 w-4" />
          </button>
        )}
      </div>

      {/* Navigation Links */}
      <nav className="flex-1 space-y-1.5 px-2.5 py-4 overflow-y-auto overflow-x-hidden">
        {!isCollapsed && (
          <div className="px-2.5 pb-2 text-[10px] font-bold uppercase tracking-wider text-muted-foreground/70 animate-fade-in">
            Monitoreo & Control
          </div>
        )}

        {visibleNavItems.map(item => {
          const Icon = item.icon;
          const isActive = currentPage === item.id;

          return (
            <div key={item.id} className="relative group">
              <button
                onClick={() => onSelectPage(item.id)}
                className={cn(
                  'relative flex w-full items-center rounded-xl text-xs font-medium transition-all duration-150',
                  isCollapsed
                    ? 'justify-center py-2.5 px-0'
                    : 'justify-between px-3 py-2.5',
                  isActive
                    ? 'bg-primary text-primary-foreground shadow-md shadow-primary/20 font-semibold'
                    : 'text-muted-foreground hover:bg-muted/60 hover:text-foreground'
                )}
              >
                <div className={cn('flex items-center', isCollapsed ? 'justify-center' : 'space-x-3')}>
                  <Icon
                    className={cn(
                      'h-5 w-5 shrink-0 transition-colors',
                      isActive ? 'text-primary-foreground' : 'text-muted-foreground group-hover:text-foreground'
                    )}
                  />
                  {!isCollapsed && (
                    <span className="truncate">{item.label}</span>
                  )}
                </div>

                {!isCollapsed && (
                  <div className="flex items-center space-x-1 shrink-0">
                    {item.badge}
                    {!isActive && (
                      <ChevronRight className="h-3 w-3 opacity-0 group-hover:opacity-60 transition-opacity" />
                    )}
                  </div>
                )}

                {/* Dot indicator when collapsed */}
                {isCollapsed && item.dotIndicator}
              </button>

              {/* Floating Tooltip when Collapsed */}
              {isCollapsed && (
                <div className="absolute left-full top-1/2 -translate-y-1/2 ml-3.5 z-50 pointer-events-none opacity-0 group-hover:opacity-100 transition-opacity duration-150 whitespace-nowrap">
                  <div className="rounded-lg bg-popover px-3 py-1.5 text-xs font-semibold text-popover-foreground shadow-xl border border-border/80 flex items-center gap-2">
                    <span>{item.label}</span>
                    {item.badge}
                  </div>
                </div>
              )}
            </div>
          );
        })}
      </nav>

      {/* System Engine Health Card */}
      <div className="p-2.5 border-t border-border/70">
        {isCollapsed ? (
          <div
            title="Motor ADMS PUSH :8080 OK | AES-256-GCM | America/Mexico_City"
            className="flex items-center justify-center p-2 rounded-xl bg-muted/20 border border-border/60 cursor-help group relative"
          >
            <Server className="h-4 w-4 text-emerald-400" />
            <span className="absolute -top-1 -right-1 h-2 w-2 rounded-full bg-emerald-400 animate-pulse ring-2 ring-card" />

            <div className="absolute left-full bottom-0 ml-3.5 z-50 pointer-events-none opacity-0 group-hover:opacity-100 transition-opacity duration-150 whitespace-nowrap">
              <div className="rounded-lg bg-popover px-3 py-2 text-[11px] text-popover-foreground shadow-xl border border-border/80 space-y-1">
                <div className="font-bold flex items-center gap-1.5 text-emerald-400">
                  <Server className="h-3 w-3" />
                  Motor ADMS PUSH :8080 OK
                </div>
                <div className="font-mono text-muted-foreground text-[10px]">Cifrado: AES-256-GCM</div>
                <div className="font-mono text-muted-foreground text-[10px]">TZ: America/Mexico_City</div>
              </div>
            </div>
          </div>
        ) : (
          <div className="rounded-xl border border-border/60 bg-muted/20 p-3 text-[11px] space-y-2 animate-fade-in">
            <div className="flex items-center justify-between text-muted-foreground">
              <span className="flex items-center gap-1.5 font-medium">
                <Server className="h-3 w-3 text-emerald-400" />
                Motor ADMS PUSH
              </span>
              <span className="font-mono text-[10px] text-emerald-400 font-semibold">:8080 OK</span>
            </div>

            <div className="flex items-center justify-between text-[10px] text-muted-foreground/80 font-mono">
              <span>Cifrado Biometría</span>
              <span className="text-foreground">AES-256-GCM</span>
            </div>

            <div className="flex items-center justify-between text-[10px] text-muted-foreground/80 font-mono">
              <span>Zona Horaria</span>
              <span className="text-foreground truncate max-w-[120px]">America/Mexico_City</span>
            </div>
          </div>
        )}

        {/* Bottom Expand/Collapse Button */}
        <button
          onClick={toggleCollapse}
          title={isCollapsed ? 'Expandir menú lateral (Ctrl+B)' : 'Colapsar menú lateral (Ctrl+B)'}
          className={cn(
            'mt-2 flex w-full items-center justify-center rounded-xl p-2 text-xs font-medium text-muted-foreground hover:bg-muted/60 hover:text-foreground transition-all border border-border/50',
            !isCollapsed && 'justify-between px-3'
          )}
        >
          {isCollapsed ? (
            <PanelLeftOpen className="h-4 w-4" />
          ) : (
            <>
              <span className="flex items-center gap-2 text-xs font-semibold">
                <PanelLeftClose className="h-4 w-4" />
                <span>Colapsar Menú</span>
              </span>
              <span className="text-[10px] font-mono text-muted-foreground/70 bg-muted px-1.5 py-0.5 rounded border border-border/40">
                Ctrl+B
              </span>
            </>
          )}
        </button>
      </div>
    </aside>
  );
};
