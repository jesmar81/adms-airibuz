import React from 'react';
import { useAuth } from '@/context/AuthContext';

interface PermissionGateProps {
  section: string;
  action: string;
  fallback?: React.ReactNode;
  children: React.ReactNode;
}

export const PermissionGate: React.FC<PermissionGateProps> = ({
  section,
  action,
  fallback = null,
  children,
}) => {
  const { can } = useAuth();

  if (!can(section, action)) {
    return <>{fallback}</>;
  }

  return <>{children}</>;
};
