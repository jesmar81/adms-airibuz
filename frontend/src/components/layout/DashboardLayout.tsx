import React from 'react';
import { Header } from './Header';
import { Sidebar, type NavPage } from './Sidebar';
import { AlertsBanner } from './AlertsBanner';

interface DashboardLayoutProps {
  currentPage: NavPage;
  onSelectPage: (page: NavPage) => void;
  wsStatus: 'connecting' | 'connected' | 'disconnected';
  soundEnabled?: boolean;
  onToggleSound?: () => void;
  liveCount?: number;
  activeDevicesCount?: number;
  children: React.ReactNode;
}

export const DashboardLayout: React.FC<DashboardLayoutProps> = ({
  currentPage,
  onSelectPage,
  wsStatus,
  soundEnabled,
  onToggleSound,
  liveCount,
  activeDevicesCount,
  children,
}) => {
  return (
    <div className="flex h-screen w-screen overflow-hidden bg-background text-foreground">
      {/* Sidebar Navigation */}
      <Sidebar
        currentPage={currentPage}
        onSelectPage={onSelectPage}
        liveCount={liveCount}
        activeDevicesCount={activeDevicesCount}
      />

      {/* Main View Area */}
      <div className="flex flex-1 flex-col overflow-hidden">
        <Header
          wsStatus={wsStatus}
          soundEnabled={soundEnabled}
          onToggleSound={onToggleSound}
          activeDevicesCount={activeDevicesCount}
        />
        <AlertsBanner />
        <main className="flex-1 overflow-y-auto p-4 md:p-6 bg-background/50">
          <div className="w-full max-w-[1920px] mx-auto space-y-6">
            {children}
          </div>
        </main>
      </div>
    </div>
  );
};
