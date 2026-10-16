import React from 'react';
import { Check, Fingerprint } from 'lucide-react';
import { cn } from '@/lib/utils';

interface FingerprintVisualizerProps {
  enrolledFids: number[]; // FIDs already enrolled
  selectedFid?: number | null;
  selectedFids?: number[];
  onSelectFid?: (fid: number) => void;
  onToggleFid?: (fid: number) => void;
  readOnly?: boolean;
}

interface FingerDef {
  fid: number;
  name: string;
  hand: 'left' | 'right';
  code: string;
}

export const FINGERS: FingerDef[] = [
  // Mano Izquierda
  { fid: 4, name: 'Meñique Izquierdo', hand: 'left', code: 'MEÑ-I' },
  { fid: 3, name: 'Anular Izquierdo', hand: 'left', code: 'ANU-I' },
  { fid: 2, name: 'Medio Izquierdo', hand: 'left', code: 'MED-I' },
  { fid: 1, name: 'Índice Izquierdo', hand: 'left', code: 'IND-I' },
  { fid: 0, name: 'Pulgar Izquierdo', hand: 'left', code: 'PUL-I' },
  // Mano Derecha
  { fid: 5, name: 'Pulgar Derecho', hand: 'right', code: 'PUL-D' },
  { fid: 6, name: 'Índice Derecho', hand: 'right', code: 'IND-D' },
  { fid: 7, name: 'Medio Derecho', hand: 'right', code: 'MED-D' },
  { fid: 8, name: 'Anular Derecho', hand: 'right', code: 'ANU-D' },
  { fid: 9, name: 'Meñique Derecho', hand: 'right', code: 'MEÑ-D' },
];

export const FingerprintVisualizer: React.FC<FingerprintVisualizerProps> = ({
  enrolledFids = [],
  selectedFid,
  selectedFids,
  onSelectFid,
  onToggleFid,
  readOnly = false,
}) => {
  const activeFids = selectedFids ?? (selectedFid !== null && selectedFid !== undefined ? [selectedFid] : []);
  const leftFingers = FINGERS.filter(f => f.hand === 'left');
  const rightFingers = FINGERS.filter(f => f.hand === 'right');

  const handleFingerClick = (fid: number) => {
    if (readOnly) return;
    if (onToggleFid) {
      onToggleFid(fid);
    } else if (onSelectFid) {
      onSelectFid(fid);
    }
  };

  const renderFingerButton = (f: FingerDef) => {
    const isEnrolled = enrolledFids.includes(f.fid);
    const isSelected = activeFids.includes(f.fid);

    return (
      <button
        key={f.fid}
        type="button"
        disabled={readOnly}
        onClick={() => handleFingerClick(f.fid)}
        title={`${f.name} (FID: ${f.fid}) ${isEnrolled ? '- Ya enrolado' : '- Disponible para enrolar'}`}
        className={cn(
          'group relative flex flex-col items-center justify-between rounded-lg p-2 transition-all border text-center select-none cursor-pointer',
          isSelected
            ? 'border-primary bg-primary/15 ring-2 ring-primary shadow-sm'
            : isEnrolled
            ? 'border-emerald-500/40 bg-emerald-500/10 hover:border-emerald-400'
            : 'border-border/80 bg-card hover:bg-muted/60 hover:border-border',
          readOnly && 'cursor-default pointer-events-none'
        )}
      >
        <div className="relative mb-1">
          <Fingerprint
            className={cn(
              'h-6 w-6 transition-colors',
              isSelected
                ? 'text-primary scale-105'
                : isEnrolled
                ? 'text-emerald-400'
                : 'text-muted-foreground/60 group-hover:text-muted-foreground'
            )}
          />
          {isEnrolled && (
            <div className="absolute -top-1 -right-1 rounded-full bg-emerald-500 p-0.5 text-black shadow-xs">
              <Check className="h-2.5 w-2.5 stroke-[3]" />
            </div>
          )}
        </div>

        <span className="font-mono text-[10px] font-bold tracking-tight text-foreground">
          {f.code}
        </span>
        <span className="font-mono text-[9px] text-muted-foreground">
          FID {f.fid}
        </span>
      </button>
    );
  };

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
        {/* Mano Izquierda */}
        <div className="rounded-xl border border-border/80 bg-muted/20 p-3.5 space-y-2">
          <div className="text-center text-xs font-semibold text-muted-foreground uppercase tracking-wider">
            Mano Izquierda (FID 0 - 4)
          </div>
          <div className="grid grid-cols-5 gap-1.5">
            {leftFingers.map(renderFingerButton)}
          </div>
        </div>

        {/* Mano Derecha */}
        <div className="rounded-xl border border-border/80 bg-muted/20 p-3.5 space-y-2">
          <div className="text-center text-xs font-semibold text-muted-foreground uppercase tracking-wider">
            Mano Derecha (FID 5 - 9)
          </div>
          <div className="grid grid-cols-5 gap-1.5">
            {rightFingers.map(renderFingerButton)}
          </div>
        </div>
      </div>

      <div className="flex flex-wrap items-center justify-center gap-4 text-[11px] text-muted-foreground">
        <span className="flex items-center gap-1.5">
          <span className="h-2.5 w-2.5 rounded-full bg-emerald-400" />
          Enrolado en SilkID ({enrolledFids.length}/10)
        </span>
        <span className="flex items-center gap-1.5">
          <span className="h-2.5 w-2.5 rounded-full border border-primary bg-primary/40" />
          Seleccionado ({activeFids.length})
        </span>
        <span className="flex items-center gap-1.5">
          <span className="h-2.5 w-2.5 rounded-full border border-border bg-card" />
          Sin huella ({10 - enrolledFids.length})
        </span>
      </div>
    </div>
  );
};
