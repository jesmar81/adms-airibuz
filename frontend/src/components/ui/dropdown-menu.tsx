import * as React from 'react';
import { cn } from '@/lib/utils';

export function DropdownMenu({ children }: { children: React.ReactNode }) {
  const [open, setOpen] = React.useState(false);
  const ref = React.useRef<HTMLDivElement>(null);

  React.useEffect(() => {
    function handleClickOutside(event: MouseEvent) {
      if (ref.current && !ref.current.contains(event.target as Node)) {
        setOpen(false);
      }
    }
    document.addEventListener('mousedown', handleClickOutside);
    return () => document.removeEventListener('mousedown', handleClickOutside);
  }, []);

  return (
    <div className="relative inline-block text-left" ref={ref}>
      {React.Children.map(children, child => {
        if (!React.isValidElement(child)) return child;
        if (child.type === DropdownMenuTrigger) {
          return React.cloneElement(child as React.ReactElement<any>, {
            onClick: () => setOpen(!open),
          });
        }
        if (child.type === DropdownMenuContent) {
          return open ? React.cloneElement(child as React.ReactElement<any>, { onClose: () => setOpen(false) }) : null;
        }
        return child;
      })}
    </div>
  );
}

export function DropdownMenuTrigger({
  asChild,
  children,
  onClick,
  className,
}: {
  asChild?: boolean;
  children: React.ReactNode;
  onClick?: () => void;
  className?: string;
}) {
  if (asChild && React.isValidElement(children)) {
    return React.cloneElement(children as React.ReactElement<any>, {
      onClick: (e: React.MouseEvent) => {
        (children.props as any).onClick?.(e);
        onClick?.();
      },
    });
  }
  return (
    <button type="button" onClick={onClick} className={cn('inline-flex items-center justify-center', className)}>
      {children}
    </button>
  );
}

export function DropdownMenuContent({
  align = 'right',
  children,
  className,
  onClose,
}: {
  align?: 'left' | 'right';
  children: React.ReactNode;
  className?: string;
  onClose?: () => void;
}) {
  return (
    <div
      onClick={onClose}
      className={cn(
        'absolute z-50 mt-2 w-56 rounded-md border border-border bg-popover p-1 text-popover-foreground shadow-lg animate-fade-in focus:outline-none',
        align === 'right' ? 'right-0' : 'left-0',
        className
      )}
    >
      {children}
    </div>
  );
}

export function DropdownMenuItem({
  children,
  onClick,
  className,
  destructive,
}: {
  children: React.ReactNode;
  onClick?: () => void;
  className?: string;
  destructive?: boolean;
}) {
  return (
    <div
      onClick={onClick}
      className={cn(
        'relative flex cursor-pointer select-none items-center rounded-sm px-3 py-2 text-xs font-medium outline-none transition-colors hover:bg-accent hover:text-accent-foreground',
        destructive && 'text-rose-500 hover:bg-rose-500/10 hover:text-rose-500',
        className
      )}
    >
      {children}
    </div>
  );
}

export function DropdownMenuSeparator() {
  return <div className="my-1 h-px bg-border/60" />;
}

export function DropdownMenuLabel({ children }: { children: React.ReactNode }) {
  return <div className="px-3 py-1.5 text-xs font-semibold text-muted-foreground uppercase tracking-wider">{children}</div>;
}
