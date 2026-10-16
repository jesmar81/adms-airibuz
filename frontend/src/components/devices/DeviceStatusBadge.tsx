import React from 'react';
import { Badge } from '@/components/ui/badge';
import type { DeviceStatus } from '@/types';

export const DeviceStatusBadge: React.FC<{ status: DeviceStatus }> = ({ status }) => {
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
