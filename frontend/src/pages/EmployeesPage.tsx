import React, { useState, useEffect, useCallback } from 'react';
import { Users, UserPlus, Fingerprint, Search, RefreshCw, DownloadCloud, HardDrive, CheckCircle2, AlertCircle, CalendarClock, FileSpreadsheet } from 'lucide-react';
import { UserTable } from '@/components/users/UserTable';
import { UserEnrollModal } from '@/components/users/UserEnrollModal';
import { UserFormModal } from '@/components/users/UserFormModal';
import { UserImportModal } from '@/components/users/UserImportModal';
import { ShiftAssignModal } from '@/components/shifts/ShiftAssignModal';
import { Button } from '@/components/ui/button';
import { SearchInput } from '@/components/ui/input';
import { getUsers, deleteUser, syncUsersFromTerminal } from '@/api/users';
import { getDevices } from '@/api/devices';
import { getShifts } from '@/api/shifts';
import { useWebSocket } from '@/hooks/useWebSocket';
import { PermissionGate } from '@/components/common/PermissionGate';
import type { BiometricUser, Device, Shift, WebSocketEvent } from '@/types';

export const EmployeesPage: React.FC = () => {
  const [users, setUsers] = useState<BiometricUser[]>([]);
  const [devices, setDevices] = useState<Device[]>([]);
  const [shifts, setShifts] = useState<Shift[]>([]);
  const [selectedDeviceId, setSelectedDeviceId] = useState<string>('');
  const [searchTerm, setSearchTerm] = useState('');
  const [enrollUser, setEnrollUser] = useState<BiometricUser | null>(null);
  const [editingUser, setEditingUser] = useState<BiometricUser | null>(null);
  const [isShiftAssignOpen, setIsShiftAssignOpen] = useState(false);
  const [selectedUserForShift, setSelectedUserForShift] = useState<BiometricUser | null>(null);
  const [isFormOpen, setIsFormOpen] = useState(false);
  const [isImportOpen, setIsImportOpen] = useState(false);
  const [isLoading, setIsLoading] = useState(false);
  const [isSyncing, setIsSyncing] = useState(false);
  const [syncStatus, setSyncStatus] = useState<{ type: 'success' | 'error'; message: string } | null>(null);

  const loadData = useCallback(async () => {
    setIsLoading(true);
    try {
      const [userData, devData, shiftsData] = await Promise.all([
        getUsers({
          search: searchTerm,
          device_id: selectedDeviceId || undefined,
        }),
        getDevices(),
        getShifts(),
      ]);
      setUsers(userData.items || []);
      setDevices(devData || []);
      setShifts(shiftsData || []);

      // Pre-select first device if none selected
      if (!selectedDeviceId && devData.length > 0) {
        setSelectedDeviceId(devData[0].id);
      }
    } catch (err) {
      console.warn('Error cargando datos de empleados:', err);
    } finally {
      setIsLoading(false);
    }
  }, [searchTerm, selectedDeviceId]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  // Suscribirse a eventos biométricos en tiempo real vía WebSocket
  const handleWebSocketMessage = useCallback((event: WebSocketEvent) => {
    if (event.event === 'FINGERPRINT_ENROLLED' || event.event === 'USERS_SYNCED' || event.event === 'ENROLL_COMMAND_CONFIRMED') {
      loadData();
    }
  }, [loadData]);

  useWebSocket({
    onMessage: handleWebSocketMessage,
  });

  const handleSyncFromTerminal = async () => {
    const targetDevId = selectedDeviceId || devices[0]?.id;
    if (!targetDevId) {
      setSyncStatus({
        type: 'error',
        message: 'No hay ninguna terminal conectada para sincronizar.',
      });
      return;
    }

    const targetDev = devices.find(d => d.id === targetDevId);
    setIsSyncing(true);
    setSyncStatus(null);

    try {
      const res = await syncUsersFromTerminal(targetDevId);
      setSyncStatus({
        type: 'success',
        message: `${res.message} Terminal: ${targetDev?.alias || targetDev?.sn || 'SilkFP-100TA'}. Sincronizando en segundo plano...`,
      });
      // Sondeo progresivo mientras el reloj procesa y transmite los lotes OPERLOG
      [2000, 5000, 9000, 14000].forEach(delay => {
        setTimeout(() => {
          loadData();
        }, delay);
      });
    } catch (err: any) {
      setSyncStatus({
        type: 'error',
        message: err.message || 'Error al despachar la directiva de sincronización a la terminal.',
      });
    } finally {
      setIsSyncing(false);
    }
  };

  const handleDelete = async (user: BiometricUser) => {
    if (
      window.confirm(
        `¿Estás seguro de dar de baja al trabajador ${user.name} (PIN: ${user.pin})? Esto encolará una orden de borrado en el reloj checador.`
      )
    ) {
      await deleteUser(user.pin);
      await loadData();
    }
  };

  const handleAssignShift = (user?: BiometricUser) => {
    setSelectedUserForShift(user || null);
    setIsShiftAssignOpen(true);
  };

  const handleEdit = (user: BiometricUser) => {
    setEditingUser(user);
    setIsFormOpen(true);
  };

  const handleCreateNew = () => {
    setEditingUser(null);
    setIsFormOpen(true);
  };

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <div className="flex items-center space-x-2.5">
            <Users className="h-5 w-5 text-primary" />
            <h1 className="text-2xl font-bold tracking-tight text-foreground">
              Personal & Credenciales Biométricas
            </h1>
          </div>
          <p className="text-xs text-muted-foreground mt-1">
            Gestión de trabajadores (México), tarjetas RFID, enrolamiento de huellas SilkID y sincronización PUSH.
          </p>
        </div>

        {/* Action Buttons */}
        <div className="flex flex-wrap items-center gap-2">
          <PermissionGate section="schedules" action="update">
            <Button
              size="sm"
              variant="outline"
              onClick={() => handleAssignShift()}
              className="h-8 text-xs border-primary/30 text-foreground hover:bg-primary/10 flex items-center gap-1.5"
              title="Asignar rol de turno u horario laboral a un trabajador"
            >
              <CalendarClock className="h-3.5 w-3.5 text-primary" />
              Asignar Turno
            </Button>
          </PermissionGate>

          <PermissionGate section="devices" action="update">
            <Button
              size="sm"
              variant="outline"
              onClick={handleSyncFromTerminal}
              disabled={isSyncing || devices.length === 0}
              className="h-8 text-xs border-primary/30 text-foreground hover:bg-primary/10 flex items-center gap-1.5"
              title="Despachar DATA QUERY USERINFO a la terminal seleccionada para descargar usuarios"
            >
              <DownloadCloud className={`h-3.5 w-3.5 text-primary ${isSyncing ? 'animate-bounce' : ''}`} />
              {isSyncing ? 'Sincronizando Reloj...' : 'Descargar desde Reloj'}
            </Button>
          </PermissionGate>

          <PermissionGate section="employees" action="create">
            <Button
              size="sm"
              variant="outline"
              onClick={() => setIsImportOpen(true)}
              className="h-8 text-xs border-primary/30 text-foreground hover:bg-primary/10 flex items-center gap-1.5"
              title="Importar trabajadores masivamente desde Excel o archivo CSV"
            >
              <FileSpreadsheet className="h-3.5 w-3.5 text-primary" />
              Importar Trabajadores
            </Button>

            <Button
              size="sm"
              onClick={handleCreateNew}
              className="h-8 text-xs flex items-center gap-1.5 bg-primary text-primary-foreground hover:bg-primary/90 shadow-sm"
            >
              <UserPlus className="h-3.5 w-3.5" />
              Nuevo Trabajador
            </Button>
          </PermissionGate>
        </div>
      </div>

      {/* Sync Status Banner */}
      {syncStatus && (
        <div
          className={`rounded-xl p-3 text-xs border flex items-center justify-between ${
            syncStatus.type === 'success'
              ? 'bg-emerald-500/10 text-emerald-400 border-emerald-500/20'
              : 'bg-rose-500/10 text-rose-400 border-rose-500/20'
          }`}
        >
          <div className="flex items-center gap-2">
            {syncStatus.type === 'success' ? (
              <CheckCircle2 className="h-4 w-4 shrink-0" />
            ) : (
              <AlertCircle className="h-4 w-4 shrink-0" />
            )}
            <span>{syncStatus.message}</span>
          </div>
          <Button
            variant="ghost"
            size="sm"
            onClick={() => setSyncStatus(null)}
            className="h-6 px-2 text-[10px]"
          >
            Cerrar
          </Button>
        </div>
      )}

      {/* Control Bar: Terminal Selector + Search + Stats */}
      <div className="flex flex-col lg:flex-row items-stretch lg:items-center justify-between gap-3 rounded-xl border border-border/80 bg-card/60 p-4 backdrop-blur-md">
        <div className="flex flex-col sm:flex-row items-stretch sm:items-center gap-3 flex-1">
          {/* Terminal Selector Dropdown */}
          <div className="flex items-center gap-2">
            <HardDrive className="h-4 w-4 text-muted-foreground shrink-0" />
            <select
              value={selectedDeviceId}
              onChange={e => setSelectedDeviceId(e.target.value)}
              className="h-8 rounded-md border border-input bg-card px-2.5 text-xs font-medium text-foreground cursor-pointer focus:outline-none focus:ring-1 focus:ring-primary min-w-[200px]"
            >
              <option value="">Todas las terminales ({devices.length})</option>
              {devices.map(dev => (
                <option key={dev.id} value={dev.id}>
                  {dev.alias} ({dev.sn}) - {dev.status.toUpperCase()}
                </option>
              ))}
            </select>
          </div>

          {/* Search Input */}
          <div className="flex-1 max-w-sm">
            <SearchInput
              placeholder="Buscar por Nombre, PIN, No. Trabajador, RFC, CURP..."
              value={searchTerm}
              onChange={e => setSearchTerm(e.target.value)}
              className="h-8 text-xs"
            />
          </div>
        </div>

        {/* Counters & Refresh */}
        <div className="flex items-center justify-between sm:justify-end space-x-4 text-xs text-muted-foreground pt-2 lg:pt-0 border-t lg:border-t-0 border-border/60">
          <span>
            Trabajadores: <strong className="text-foreground font-mono">{users.length}</strong>
          </span>
          <span>
            Huellas SilkID:{' '}
            <strong className="text-emerald-400 font-mono">
              {users.reduce((acc, u) => acc + (u.fingerprints_count || 0), 0)}
            </strong>
          </span>
          <Button
            variant="ghost"
            size="icon"
            onClick={loadData}
            className="h-7 w-7"
            title="Recargar listado"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${isLoading ? 'animate-spin' : ''}`} />
          </Button>
        </div>
      </div>

      {/* Users Table */}
      <UserTable
        users={users}
        onEnrollFingerprint={u => setEnrollUser(u)}
        onEditUser={handleEdit}
        onDeleteUser={handleDelete}
        onAssignShift={handleAssignShift}
      />

      {/* Shift Assignment Modal */}
      <ShiftAssignModal
        shifts={shifts}
        users={users}
        open={isShiftAssignOpen}
        initialUserId={selectedUserForShift?.id}
        onClose={() => {
          setIsShiftAssignOpen(false);
          setSelectedUserForShift(null);
        }}
        onSuccess={loadData}
      />

      {/* Remote Fingerprint Enrollment Modal */}
      {enrollUser && (
        <UserEnrollModal
          user={enrollUser}
          devices={devices}
          open={!!enrollUser}
          onClose={() => setEnrollUser(null)}
          onEnrollSuccess={loadData}
        />
      )}

      {/* Create / Edit Employee Modal with Mexican Labor & Tax fields */}
      <UserFormModal
        devices={devices}
        user={editingUser}
        initialDeviceId={selectedDeviceId}
        open={isFormOpen}
        onClose={() => {
          setIsFormOpen(false);
          setEditingUser(null);
        }}
        onSuccess={loadData}
      />

      {/* Mass Employee Import Modal from CSV / Excel */}
      <UserImportModal
        devices={devices}
        open={isImportOpen}
        onClose={() => setIsImportOpen(false)}
        onSuccess={loadData}
      />
    </div>
  );
};
