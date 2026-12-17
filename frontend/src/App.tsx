import React, { useState, useEffect } from 'react';
import { AuthProvider, useAuth } from '@/context/AuthContext';
import { ThemeProvider } from '@/context/ThemeContext';
import { DashboardLayout } from '@/components/layout/DashboardLayout';
import type { NavPage } from '@/components/layout/Sidebar';
import { LoginPage } from '@/pages/LoginPage';
import { DashboardPage } from '@/pages/DashboardPage';
import { LiveAttendancePage } from '@/pages/LiveAttendancePage';
import { DevicesPage } from '@/pages/DevicesPage';
import { EmployeesPage } from '@/pages/EmployeesPage';
import { SchedulesPage } from '@/pages/SchedulesPage';
import { ReportsPage } from '@/pages/ReportsPage';
import { SecurityPage } from '@/pages/SecurityPage';
import { CompliancePage } from '@/pages/CompliancePage';
import { useLiveAttendance } from '@/hooks/useLiveAttendance';
import { getDevices } from '@/api/devices';
import { ErrorBoundary } from '@/components/common/ErrorBoundary';
import { MfaRequiredPage } from '@/components/security/MfaSetup';

const AppContent: React.FC = () => {
  const { isAuthenticated: sesionAbierta, user } = useAuth();
  const mfaPendiente = !!user?.mfa_pendiente;
  const isAuthenticated = sesionAbierta && !mfaPendiente;
  const [currentPage, setCurrentPage] = useState<NavPage>('dashboard');
  const [activeDevicesCount, setActiveDevicesCount] = useState<number>(1);

  useEffect(() => {
    if (!isAuthenticated) return;
    const fetchDeviceTelemetry = () => {
      getDevices()
        .then(devs => {
          const online = devs.filter(d => d.status === 'online').length;
          setActiveDevicesCount(online);
        })
        .catch(() => {});
    };
    fetchDeviceTelemetry();
    const interval = setInterval(fetchDeviceTelemetry, 15000);
    return () => clearInterval(interval);
  }, [isAuthenticated]);

  const {
    punches,
    wsStatus,
    soundEnabled,
    setSoundEnabled,
    clearFeed,
    reconnect,
  } = useLiveAttendance(100, isAuthenticated);

  if (sesionAbierta && mfaPendiente) {
    return <MfaRequiredPage />;
  }
  if (!isAuthenticated) {
    return <LoginPage />;
  }

  const renderCurrentPage = () => {
    switch (currentPage) {
      case 'dashboard':
        return (
          <DashboardPage
            recentPunches={punches}
            onNavigateToLive={() => setCurrentPage('live')}
            onNavigateToDevices={() => setCurrentPage('devices')}
            onNavigateToEmployees={() => setCurrentPage('employees')}
            onNavigateToReports={() => setCurrentPage('reports')}
            onNavigateToSchedules={() => setCurrentPage('schedules')}
          />
        );
      case 'live':
        return (
          <LiveAttendancePage
            punches={punches}
            wsStatus={wsStatus}
            soundEnabled={soundEnabled}
            onToggleSound={() => setSoundEnabled(prev => !prev)}
            onClear={clearFeed}
            onReconnect={reconnect}
          />
        );
      case 'devices':
        return <DevicesPage />;
      case 'employees':
        return <EmployeesPage />;
      case 'schedules':
        return <SchedulesPage />;
      case 'reports':
        return <ReportsPage />;
      case 'compliance':
        return <CompliancePage />;
      case 'security':
        return <SecurityPage />;
      default:
        return (
          <DashboardPage
            recentPunches={punches}
            onNavigateToLive={() => setCurrentPage('live')}
            onNavigateToDevices={() => setCurrentPage('devices')}
            onNavigateToEmployees={() => setCurrentPage('employees')}
            onNavigateToReports={() => setCurrentPage('reports')}
            onNavigateToSchedules={() => setCurrentPage('schedules')}
          />
        );
    }
  };

  return (
    <DashboardLayout
      currentPage={currentPage}
      onSelectPage={setCurrentPage}
      wsStatus={wsStatus}
      soundEnabled={soundEnabled}
      onToggleSound={() => setSoundEnabled(prev => !prev)}
      liveCount={punches.length}
      activeDevicesCount={activeDevicesCount}
    >
      {renderCurrentPage()}
    </DashboardLayout>
  );
};

export const App: React.FC = () => {
  return (
    <ErrorBoundary>
      <ThemeProvider>
        <AuthProvider>
          <AppContent />
        </AuthProvider>
      </ThemeProvider>
    </ErrorBoundary>
  );
};

export default App;
