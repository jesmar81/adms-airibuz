import React, { useState, useEffect } from 'react';
import { CalendarClock, Plus, UserCheck, ShieldAlert, Sparkles, Calendar, Clock, Utensils, LogOut, Coffee } from 'lucide-react';
import { ShiftTable } from '@/components/shifts/ShiftTable';
import { ShiftFormModal } from '@/components/shifts/ShiftFormModal';
import { ShiftDaySchedulesModal } from '@/components/shifts/ShiftDaySchedulesModal';
import { LaborCompliancePanel } from '@/components/shifts/LaborCompliancePanel';
import { ShiftAssignModal } from '@/components/shifts/ShiftAssignModal';
import { HolidayManager } from '@/components/shifts/HolidayManager';
import { OvertimeManager } from '@/components/shifts/OvertimeManager';
import { BreakOverrideManager } from '@/components/shifts/BreakOverrideManager';
import { Button } from '@/components/ui/button';
import { Tabs, TabsList, TabsTrigger, TabsContent } from '@/components/ui/tabs';
import { getShifts } from '@/api/shifts';
import { getUsers } from '@/api/users';
import type { Shift, BiometricUser } from '@/types';

export const SchedulesPage: React.FC = () => {
  const [activeTab, setActiveTab] = useState('turnos');
  const [shifts, setShifts] = useState<Shift[]>([]);
  const [users, setUsers] = useState<BiometricUser[]>([]);
  const [isFormOpen, setIsFormOpen] = useState(false);
  const [shiftToEdit, setShiftToEdit] = useState<Shift | null>(null);
  const [isAssignOpen, setIsAssignOpen] = useState(false);
  const [daysShift, setDaysShift] = useState<Shift | null>(null);

  const loadData = async () => {
    try {
      const [shiftsData, usersData] = await Promise.all([
        getShifts(),
        getUsers(),
      ]);
      setShifts(shiftsData);
      setUsers(usersData.items);
    } catch (err) {
      console.error('Error cargando turnos:', err);
    }
  };

  useEffect(() => {
    loadData();
  }, []);

  const handleEditShift = (shift: Shift) => {
    setShiftToEdit(shift);
    setIsFormOpen(true);
  };

  const handleNewShift = () => {
    setShiftToEdit(null);
    setIsFormOpen(true);
  };

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <div className="flex items-center space-x-2.5">
            <CalendarClock className="h-6 w-6 text-primary" />
            <h1 className="text-2xl font-bold tracking-tight text-foreground">
              Control de Horarios, Festivos & Tiempo Extra
            </h1>
          </div>
          <p className="text-xs text-muted-foreground mt-1">
            Configuración de turnos, horario de comida, salida automática, días inhábiles LFT y autorización de horas extras
          </p>
        </div>

        {activeTab === 'turnos' && (
          <div className="flex items-center space-x-2">
            <Button
              variant="outline"
              size="sm"
              onClick={() => setIsAssignOpen(true)}
              className="h-8 text-xs flex items-center gap-1.5"
            >
              <UserCheck className="h-3.5 w-3.5 text-primary" />
              Asignar Turno
            </Button>

            <Button
              size="sm"
              onClick={handleNewShift}
              className="h-8 text-xs flex items-center gap-1.5"
            >
              <Plus className="h-3.5 w-3.5" />
              Nuevo Turno
            </Button>
          </div>
        )}
      </div>

      {/* Tabs Navigation */}
      <Tabs value={activeTab} onValueChange={setActiveTab}>
        <TabsList className="bg-muted/40 p-1 border border-border">
          <TabsTrigger value="turnos" className="flex items-center gap-2 text-xs">
            <CalendarClock className="h-3.5 w-3.5" />
            Turnos & Horarios
          </TabsTrigger>

          <TabsTrigger value="overrides" className="flex items-center gap-2 text-xs">
            <Coffee className="h-3.5 w-3.5 text-amber-500" />
            Excepciones Comida & Picnic
          </TabsTrigger>

          <TabsTrigger value="festivos" className="flex items-center gap-2 text-xs">
            <Calendar className="h-3.5 w-3.5 text-blue-400" />
            Días Festivos & Empresa
          </TabsTrigger>

          <TabsTrigger value="overtime" className="flex items-center gap-2 text-xs">
            <Clock className="h-3.5 w-3.5 text-amber-400" />
            Tiempo Extra (LFT)
          </TabsTrigger>
        </TabsList>

        {/* Tab 1: Turnos & Horarios */}
        <TabsContent value="turnos" className="space-y-4 mt-4">
          {/* Policy summary box */}
          <div className="rounded-xl border border-border/80 bg-muted/20 p-4 space-y-2">
            <div className="flex items-center space-x-2 text-xs font-semibold text-foreground">
              <Sparkles className="h-4 w-4 text-amber-400" />
              <span>Reglas de Turno y Conciliación Automatizada</span>
            </div>
            <div className="grid grid-cols-1 md:grid-cols-4 gap-3 text-xs text-muted-foreground">
              <div className="rounded-lg bg-card p-3 border border-border/60">
                <strong className="text-foreground flex items-center gap-1.5 mb-1">
                  <Utensils className="h-3.5 w-3.5 text-amber-400" />
                  Horario de Comida
                </strong>
                Tiempo de descanso legal (Art. 63 LFT). Se descuenta de la duración bruta para obtener las horas efectivas trabajadas.
              </div>
              <div className="rounded-lg bg-card p-3 border border-border/60">
                <strong className="text-amber-500 flex items-center gap-1.5 mb-1">
                  <Coffee className="h-3.5 w-3.5 text-amber-500" />
                  Picnic / Descanso (11:00)
                </strong>
                Pausas breves de 10 min configurables. Computan como tiempo pagado de trabajo según la Ley Federal del Trabajo.
              </div>
              <div className="rounded-lg bg-card p-3 border border-border/60">
                <strong className="text-emerald-400 flex items-center gap-1.5 mb-1">
                  <LogOut className="h-3.5 w-3.5 text-emerald-400" />
                  Salida Automática
                </strong>
                Si el colaborador no checa salida, el sistema cierra la jornada a la hora fin de turno automáticamente, sin generar incidencias.
              </div>
              <div className="rounded-lg bg-card p-3 border border-border/60">
                <strong className="text-amber-400 flex items-center gap-1.5 mb-1">
                  <Clock className="h-3.5 w-3.5 text-amber-400" />
                  Tiempo Extra Automático
                </strong>
                Checadas manuales posteriores a la salida se canalizan como tiempo extra a la pestaña de RRHH para su autorización legal.
              </div>
            </div>
          </div>

          {/* Shifts Table */}
          <LaborCompliancePanel refreshKey={shifts} />
          <ShiftTable shifts={shifts} onEdit={handleEditShift} onEditDays={s => setDaysShift(s)} />
        </TabsContent>

        {/* Tab 2: Excepciones de Comida & Picnic */}
        <TabsContent value="overrides" className="space-y-4 mt-4">
          <BreakOverrideManager />
        </TabsContent>

        {/* Tab 3: Días Festivos & Empresa */}
        <TabsContent value="festivos" className="space-y-4 mt-4">
          <HolidayManager />
        </TabsContent>

        {/* Tab 4: Tiempo Extra */}
        <TabsContent value="overtime" className="space-y-4 mt-4">
          <OvertimeManager />
        </TabsContent>
      </Tabs>

      {/* Modals */}
      <ShiftFormModal
        open={isFormOpen}
        onClose={() => {
          setIsFormOpen(false);
          setShiftToEdit(null);
        }}
        onSuccess={(saved, created) => {
          loadData();
          if (created) setDaysShift(saved);
        }}
        shiftToEdit={shiftToEdit}
      />

      <ShiftDaySchedulesModal
        open={daysShift !== null}
        shift={daysShift}
        onOpenChange={o => !o && setDaysShift(null)}
        onSaved={loadData}
      />

      <ShiftAssignModal
        shifts={shifts}
        users={users}
        open={isAssignOpen}
        onClose={() => setIsAssignOpen(false)}
        onSuccess={loadData}
      />
    </div>
  );
};
