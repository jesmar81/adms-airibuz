import * as React from 'react';
import { cn } from '@/lib/utils';

export interface BadgeProps extends React.HTMLAttributes<HTMLDivElement> {
  variant?: 'default' | 'secondary' | 'destructive' | 'outline' | 'success' | 'warning' | 'info' | 'online' | 'offline';
}

export function Badge({ className, variant = 'default', children, ...props }: BadgeProps) {
  const variants = {
    default: 'border-transparent bg-primary text-primary-foreground shadow',
    secondary: 'border-transparent bg-secondary text-secondary-foreground hover:bg-secondary/80',
    destructive: 'border-transparent bg-destructive/15 text-rose-500 border border-rose-500/20',
    outline: 'text-foreground border border-border',
    success: 'bg-emerald-500/10 text-emerald-500 border border-emerald-500/20 font-medium',
    warning: 'bg-amber-500/10 text-amber-500 border border-amber-500/20 font-medium',
    info: 'bg-sky-500/10 text-sky-500 border border-sky-500/20 font-medium',
    online: 'bg-emerald-500/10 text-emerald-400 border border-emerald-500/30 flex items-center gap-1.5',
    offline: 'bg-zinc-500/10 text-zinc-400 border border-zinc-500/20 flex items-center gap-1.5',
  };

  return (
    <div
      className={cn(
        'inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-semibold transition-colors focus:outline-none focus:ring-2 focus:ring-ring focus:ring-offset-2',
        variants[variant],
        className
      )}
      {...props}
    >
      {variant === 'online' && (
        <span className="relative flex h-2 w-2">
          <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-emerald-400 opacity-75"></span>
          <span className="relative inline-flex rounded-full h-2 w-2 bg-emerald-500"></span>
        </span>
      )}
      {variant === 'offline' && (
        <span className="inline-flex rounded-full h-2 w-2 bg-zinc-400"></span>
      )}
      {children}
    </div>
  );
}
