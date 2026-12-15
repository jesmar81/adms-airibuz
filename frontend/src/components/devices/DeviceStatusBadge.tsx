import React from 'react';
import { Badge } from '@/components/ui/badge';
import type { DeviceStatus, DeviceAuthorizationStatus } from '@/types';

interface DeviceStatusBadgeProps {
  status: DeviceStatus;
  authStatus?: DeviceAuthorizationStatus;
}

export const DeviceStatusBadge: React.FC<DeviceStatusBadgeProps> = ({ status, authStatus = 'authorized' }) => {
  if (authStatus === 'blocked') {
    return (
      <Badge variant="destructive" className="font-mono text-[10px] font-bold bg-rose-500/20 text-rose-400 border border-rose-500/30">
        LISTA NEGRA
      </Badge>
    );
  }

  if (authStatus === 'pending') {
    return (
      <Badge variant="warning" className="font-mono text-[10px] font-bold bg-amber-500/20 text-amber-400 border border-amber-500/30 animate-pulse">
        CUARENTENA
      </Badge>
    );
  }

  if (status === 'online') {
    return (
      <Badge variant="online" className="font-mono text-[11px] font-semibold">
        ONLINE
      </Badge>
    );
  }

  return (
    <Badge variant="offline" className="font-mono text-[11px] font-semibold">
      OFFLINE
    </Badge>
  );
};
