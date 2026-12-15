import React, { useState, useEffect } from 'react';
import {
  Users,
  Clock,
  AlertTriangle,
  Cpu,
  ArrowUpRight,
  Radio,
  CheckCircle2,
  TrendingUp,
  Activity,
  FileSpreadsheet,
  BarChart3,
  Calendar,
  Layers,
} from 'lucide-react';
import { Card, CardHeader, CardTitle, CardContent } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Tabs, TabsList, TabsTrigger, TabsContent } from '@/components/ui/tabs';
import { AttendanceCard } from '@/components/live/AttendanceCard';
import {
  DonutChart,
  WeeklyTrendChart,
  HourlyPunchChart,
  PayrollSummaryCard,
  BiometricHealthCard,
} from '@/components/dashboard';
import { getDashboardMetrics } from '@/api/attendances';
import type { DashboardMetrics, AttendancePunch } from '@/types';

interface DashboardPageProps {
  recentPunches: AttendancePunch[];
  onNavigateToLive: () => void;
  onNavigateToDevices: () => void;
  onNavigateToEmployees?: () => void;
  onNavigateToReports?: () => void;
  onNavigateToSchedules?: () => void;
}

export const DashboardPage: React.FC<DashboardPageProps> = ({
  recentPunches,
  onNavigateToLive,
  onNavigateToDevices,
  onNavigateToEmployees,
  onNavigateToReports,
  onNavigateToSchedules,
}) => {
  const [metrics, setMetrics] = useState<DashboardMetrics>({
    totalPunchesToday: 0,
    punctualityRate: 100,
    latePunchesToday: 0,
    absencesToday: 0,
    onTimeToday: 0,
    incidentsToday: 0,
    totalMinutesWorkedToday: 0,
    totalOvertimeMinutesToday: 0,
    totalLateMinutesToday: 0,
    activeDevicesCount: 0,
    totalDevicesCount: 0,
    activeEmployeesCount: 0,
    hourlyPunches: [],
    weeklyTrend: [],
    attendanceBreakdown: [],
  });
  const [activeTab, setActiveTab] = useState<'hourly' | 'weekly'>('hourly');
  const [isLoading, setIsLoading] = useState<boolean>(true);

  const fetchMetrics = () => {
    getDashboardMetrics()
      .then((data) => {
        if (data) {
          setMetrics(data);
        }
      })
      .catch((err) => {
        console.error('Error fetching dashboard metrics:', err);
      })
      .finally(() => {
        setIsLoading(false);
      });
  };

  useEffect(() => {
    fetchMetrics();
    // Poll metrics every 30 seconds for live updates
    const interval = setInterval(fetchMetrics, 30000);
    return () => clearInterval(interval);
  }, []);

  // Format punctuality badge color
  const punctualityColor =
    metrics.punctualityRate >= 85
      ? 'text-emerald-400 bg-emerald-500/10'
      : metrics.punctualityRate >= 60
      ? 'text-amber-400 bg-amber-500/10'
      : 'text-rose-400 bg-rose-500/10';

  return (
    <div className="space-y-6 animate-in fade-in duration-300">
      {/* Page Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 border-b border-border/40 pb-5">
        <div>
          <div className="flex items-center space-x-2">
            <h1 className="text-2xl font-bold tracking-tight text-foreground">
              Panel Ejecutivo de Asistencia
            </h1>
            <Badge
              variant="outline"
              className="font-mono text-[11px] bg-primary/10 text-primary border-primary/20 hidden md:inline-flex"
            >
              ADMS PUSH v2.0
            </Badge>
          </div>
          <p className="text-xs text-muted-foreground mt-1">
            Telemetría biométrica en vivo de terminales ZKTeco SilkFP-100TA y análisis de jornada
          </p>
        </div>

        <div className="flex items-center space-x-2.5">
          {onNavigateToReports && (
            <Button
              variant="outline"
              size="sm"
              onClick={onNavigateToReports}
              className="border-border/80 hover:bg-muted/50 text-xs flex items-center gap-1.5"
            >
              <FileSpreadsheet className="h-3.5 w-3.5 text-muted-foreground" />
              <span>Reportes Nómina</span>
            </Button>
          )}

          <Button
            variant="outline"
            size="sm"
            onClick={onNavigateToLive}
            className="border-emerald-500/40 text-emerald-400 hover:bg-emerald-500/10 flex items-center gap-1.5 shadow-xs"
          >
            <Radio className="h-3.5 w-3.5 animate-pulse text-emerald-400" />
            <span className="font-medium">Abrir Mission Control</span>
          </Button>
        </div>
      </div>

      {/* Primary KPI Cards Grid */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {/* Total Punches */}
        <Card className="border-border/80 bg-card/70 backdrop-blur-sm relative overflow-hidden group hover:border-primary/40 transition-all">
          <div className="absolute top-0 right-0 w-24 h-24 bg-primary/5 rounded-full blur-2xl pointer-events-none" />
          <CardHeader className="flex flex-row items-center justify-between pb-2">
            <CardTitle className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">
              Total Checadas Hoy
            </CardTitle>
            <div className="rounded-lg bg-primary/10 p-2 text-primary">
              <Clock className="h-4 w-4" />
            </div>
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-bold font-mono text-foreground tracking-tight">
              {metrics.totalPunchesToday}
            </div>
            <div className="flex items-center space-x-1.5 text-[11px] text-muted-foreground font-medium mt-1">
              <Activity className="h-3 w-3 text-primary" />
              <span>
                {metrics.totalPunchesToday === 1
                  ? '1 marca registrada hoy'
                  : `${metrics.totalPunchesToday} marcas registradas hoy`}
              </span>
            </div>
          </CardContent>
        </Card>

        {/* Punctuality Rate */}
        <Card className="border-border/80 bg-card/70 backdrop-blur-sm relative overflow-hidden group hover:border-emerald-500/40 transition-all">
          <div className="absolute top-0 right-0 w-24 h-24 bg-emerald-500/5 rounded-full blur-2xl pointer-events-none" />
          <CardHeader className="flex flex-row items-center justify-between pb-2">
            <CardTitle className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">
              Índice de Puntualidad
            </CardTitle>
            <div className="rounded-lg bg-emerald-500/10 p-2 text-emerald-400">
              <CheckCircle2 className="h-4 w-4" />
            </div>
          </CardHeader>
          <CardContent>
            <div className="flex items-baseline space-x-2">
              <span className="text-2xl font-bold font-mono text-emerald-400 tracking-tight">
                {metrics.punctualityRate}%
              </span>
              <span className="text-[10px] text-muted-foreground font-mono">
                promedio
              </span>
            </div>
            <div className="w-full bg-muted/40 h-1.5 rounded-full overflow-hidden mt-2 border border-border/40">
              <div
                className="h-full bg-emerald-500 rounded-full transition-all duration-500"
                style={{ width: `${metrics.punctualityRate}%` }}
              />
            </div>
          </CardContent>
        </Card>

        {/* Late Punches / Retardos */}
        <Card className="border-border/80 bg-card/70 backdrop-blur-sm relative overflow-hidden group hover:border-amber-500/40 transition-all">
          <div className="absolute top-0 right-0 w-24 h-24 bg-amber-500/5 rounded-full blur-2xl pointer-events-none" />
          <CardHeader className="flex flex-row items-center justify-between pb-2">
            <CardTitle className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">
              Retardos Acumulados
            </CardTitle>
            <div className="rounded-lg bg-amber-500/10 p-2 text-amber-400">
              <AlertTriangle className="h-4 w-4" />
            </div>
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-bold font-mono text-amber-400 tracking-tight">
              {metrics.latePunchesToday}
            </div>
            <div className="flex items-center space-x-1.5 text-[11px] text-muted-foreground font-medium mt-1">
              <span>
                {metrics.totalLateMinutesToday && metrics.totalLateMinutesToday > 0
                  ? `${metrics.totalLateMinutesToday} min de demora total`
                  : 'Sin demora acumulada'}
              </span>
            </div>
          </CardContent>
        </Card>

        {/* Active Biometric Terminals */}
        <Card
          className="border-border/80 bg-card/70 backdrop-blur-sm relative overflow-hidden group cursor-pointer hover:border-sky-500/50 transition-all"
          onClick={onNavigateToDevices}
        >
          <div className="absolute top-0 right-0 w-24 h-24 bg-sky-500/5 rounded-full blur-2xl pointer-events-none" />
          <CardHeader className="flex flex-row items-center justify-between pb-2">
            <CardTitle className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">
              Terminales SilkFP
            </CardTitle>
            <div className="rounded-lg bg-sky-500/10 p-2 text-sky-400">
              <Cpu className="h-4 w-4" />
            </div>
          </CardHeader>
          <CardContent>
            <div className="flex items-baseline space-x-2">
              <span className="text-2xl font-bold font-mono text-foreground tracking-tight">
                {metrics.activeDevicesCount}
              </span>
              <span className="text-xs text-muted-foreground font-mono">
                / {metrics.totalDevicesCount} activos
              </span>
            </div>
            <div className="flex items-center justify-between text-[11px] text-sky-400 font-medium mt-1">
              <div className="flex items-center gap-1">
                <span className="w-1.5 h-1.5 rounded-full bg-emerald-400 animate-pulse" />
                <span className="text-muted-foreground">PUSH online</span>
              </div>
              <div className="flex items-center gap-0.5">
                <span>Hardware</span>
                <ArrowUpRight className="h-3 w-3" />
              </div>
            </div>
          </CardContent>
        </Card>
      </div>

      {/* Main Charts Row: Hourly/Weekly Tabs + Attendance Donut Breakdown */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        {/* Main Interactive Chart Card (Tabs: Hoy / Tendencia 7 Días) */}
        <Card className="lg:col-span-2 border-border/80 bg-card/70 backdrop-blur-sm flex flex-col justify-between">
          <CardHeader className="flex flex-row items-center justify-between pb-2 border-b border-border/40">
            <div>
              <CardTitle className="text-sm font-semibold text-foreground flex items-center gap-2">
                <BarChart3 className="w-4 h-4 text-primary" />
                Flujo y Tendencia de Asistencia
              </CardTitle>
              <p className="text-xs text-muted-foreground mt-0.5">
                Monitoreo de checadas en tiempo real y comparativa semanal
              </p>
            </div>

            {/* View Switcher */}
            <Tabs
              value={activeTab}
              onValueChange={(val) => setActiveTab(val as 'hourly' | 'weekly')}
            >
              <TabsList className="h-8">
                <TabsTrigger value="hourly" className="text-xs py-1">
                  Hoy (Horas)
                </TabsTrigger>
                <TabsTrigger value="weekly" className="text-xs py-1">
                  Semanal (7D)
                </TabsTrigger>
              </TabsList>
            </Tabs>
          </CardHeader>

          <CardContent className="pt-4 flex-1 flex flex-col justify-center">
            {activeTab === 'hourly' ? (
              <HourlyPunchChart
                data={metrics.hourlyPunches}
                peakHour={metrics.peakHour}
              />
            ) : (
              <WeeklyTrendChart data={metrics.weeklyTrend || []} />
            )}
          </CardContent>
        </Card>

        {/* Attendance Breakdown Donut Chart */}
        <Card className="border-border/80 bg-card/70 backdrop-blur-sm flex flex-col justify-between">
          <CardContent className="pt-6 h-full flex flex-col justify-center">
            <DonutChart
              data={metrics.attendanceBreakdown || []}
              title="Distribución del Turno"
              subtitle="Estado de evaluaciones y puntualidad de hoy"
              centerMetric={{
                value: `${metrics.punctualityRate}%`,
                label: 'Puntualidad',
              }}
            />
          </CardContent>
        </Card>
      </div>

      {/* Secondary Operational Row: Payroll + Biometrics + Live Feed Preview */}
      <div className="grid grid-cols-1 gap-6 md:grid-cols-2 lg:grid-cols-3">
        {/* Payroll Hours Metric Card */}
        <PayrollSummaryCard
          totalMinutesWorked={metrics.totalMinutesWorkedToday}
          totalOvertimeMinutes={metrics.totalOvertimeMinutesToday}
          totalLateMinutes={metrics.totalLateMinutesToday}
          totalEvaluated={metrics.activeEmployeesCount}
          onNavigateToOvertime={onNavigateToSchedules}
        />

        {/* Biometric Fleet Health Card */}
        <BiometricHealthCard
          data={metrics.biometricHealth}
          onNavigateToUsers={onNavigateToEmployees}
        />

        {/* Live Feed Quick Preview */}
        <Card className="border-border/80 bg-card/70 backdrop-blur-sm flex flex-col md:col-span-2 lg:col-span-1">
          <CardHeader className="flex flex-row items-center justify-between pb-3">
            <div className="flex items-center space-x-2">
              <Activity className="h-4 w-4 text-emerald-400" />
              <CardTitle className="text-sm font-semibold text-foreground">
                Últimas Checadas
              </CardTitle>
            </div>
            <button
              onClick={onNavigateToLive}
              className="text-xs font-semibold text-primary hover:underline flex items-center gap-1"
            >
              <span>Ver feed</span>
              <ArrowUpRight className="w-3 h-3" />
            </button>
          </CardHeader>
          <CardContent className="flex-1 space-y-2 overflow-y-auto max-h-[220px] pr-1">
            {recentPunches.length === 0 ? (
              <div className="flex flex-col items-center justify-center h-32 text-center text-xs text-muted-foreground">
                <Clock className="w-6 h-6 mb-1.5 opacity-40 text-muted-foreground" />
                <span>Esperando checadas biométricas...</span>
              </div>
            ) : (
              recentPunches.slice(0, 3).map((punch) => (
                <AttendanceCard key={punch.id} punch={punch} />
              ))
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
};
