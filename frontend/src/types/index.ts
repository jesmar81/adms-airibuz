// ==========================================
// ADMS ZKTeco SilkFP-100TA Enterprise Types
// ==========================================

export type DeviceStatus = 'online' | 'offline';
export type DeviceAuthorizationStatus = 'authorized' | 'pending' | 'blocked';

export interface Device {
  id: string;
  sn: string;
  alias: string;
  ip_address: string;
  timezone: string;
  firmware: string;
  pushver: string;
  device_name: string;
  mac: string;
  user_count: number;
  fp_count: number;
  txn_count: number;
  last_seen: string | null;
  status: DeviceStatus;
  authorization_status?: DeviceAuthorizationStatus;
  blocked_reason?: string | null;
  authorized_at?: string | null;
  blocked_at?: string | null;
}

export type CommandState = 'pending' | 'sent' | 'confirmed' | 'failed';

export interface DeviceCommand {
  id: string;
  cmd_id: number;
  device_id: string;
  cmd_text: string;
  state: CommandState;
  return_code: number | null;
  response_payload: string | null;
  sent_at: string | null;
  confirmed_at: string | null;
  created_at: string;
}

export interface BiometricUser {
  id: string;
  device_id: string;
  pin: string;
  name: string;
  nombre_reloj?: string;
  priv: number; // 0 = Empleado normal, 14 = SuperAdmin
  passwd?: string;
  card?: string;
  group_no: number;
  tz_mask?: string;
  is_active: boolean;
  fingerprints_count: number;
  enrolled_fids: number[]; // FIDs del 0 al 9
  shift_id?: string;
  shift_name?: string;
  created_at?: string;
  photo?: string; // Fotografía en Base64 Data URL

  // Campos México (IMSS / SAT / LFT)
  numero_trabajador?: string;
  nombres?: string;
  apellido_paterno?: string;
  apellido_materno?: string;
  curp?: string;
  rfc?: string;
  nss_imss?: string;
  fecha_nacimiento?: string;
  fecha_alta?: string;
  fecha_baja?: string;
  motivo_baja?: number;
  motivo_baja_label?: string;
  direccion_calle?: string;
  colonia?: string;
  codigo_postal?: string;
  municipio_alcaldia?: string;
  estado?: string;
  salario_diario?: number;
  salario_diario_cotizacion?: number;
  fecha_ultimo_cambio_salario?: string;
}

export interface AttendancePunch {
  id: string;
  pin: string;
  employee_name: string;
  punch_time: string;
  status: number; // 0 = Entrada, 1 = Salida, 2 = Salida Comida, 3 = Entrada Comida
  status_label: 'Entrada' | 'Salida' | 'Salida a Comer' | 'Regreso de Comer' | 'Tiempo Extra In' | 'Tiempo Extra Out' | string;
  verify_mode: number; // 1 = Huella, 2 = Clave, 3 = Tarjeta RFID, 15 = Rostro
  verify_label: 'Huella' | 'Contraseña' | 'Tarjeta' | 'Rostro' | string;
  device_alias: string;
  device_id?: string;
  avatar_url?: string;
  punctuality_status?: 'on_time' | 'late' | 'early_departure' | 'out_of_shift';
  is_manual?: boolean;
  manual_reason?: string | null;
  operator?: string | null;
}

export interface ShiftBreakRule {
  id?: string;
  nombre: string;
  tipo: string;
  hora_inicio?: string | null;
  hora_fin?: string | null;
  minutos: number;
  tolerancia_minutos?: number;
  es_descontable: boolean;
  es_obligatoria?: boolean;
  requiere_checada?: boolean;
  dias_aplicables?: number[];
}

export interface Shift {
  id: string;
  nombre: string;
  hora_entrada: string; // "08:00:00"
  hora_salida: string;  // "17:00:00"
  tolerancia_minutos: number; // e.g. 10
  retardo_mayor_minutos: number; // e.g. 30
  dias_laborales: number[]; // [1, 2, 3, 4, 5] (1=Lunes .. 7=Domingo)
  is_active: boolean;
  assigned_employees_count?: number;
  hora_inicio_comida?: string | null;
  hora_fin_comida?: string | null;
  minutos_comida?: number | null;
  comida_descontable?: boolean;
  salida_automatica?: boolean;
  hora_inicio_picnic?: string | null;
  hora_fin_picnic?: string | null;
  minutos_picnic?: number | null;
  picnic_descontable?: boolean;
  pausas_adicionales?: ShiftBreakRule[];
}

export interface UserShiftAssignment {
  id?: string;
  user_id: string;
  employee_pin?: string;
  employee_name?: string;
  shift_id: string;
  shift_name?: string;
  start_date: string;
  end_date: string | null;
}

export type HolidayType = 'oficial_lft' | 'empresa' | 'otro';

export interface Holiday {
  id: string;
  fecha: string; // YYYY-MM-DD
  nombre: string;
  tipo: HolidayType;
  con_goce_sueldo: boolean;
  requiere_checada: boolean;
  descripcion?: string | null;
  created_at?: string;
  updated_at?: string;
}

export interface OvertimeAuthorization {
  id: string;
  biometric_user_id: string;
  employee_pin?: string;
  employee_name?: string;
  fecha: string;
  horas_detectadas: number;
  horas_autorizadas: number;
  tipo: 'doble' | 'triple';
  status: 'pendiente' | 'aprobado' | 'rechazado';
  motivo?: string | null;
  aprobado_por?: string | null;
  aprobado_at?: string | null;
  created_at: string;
  lft_warning?: string | null;
  semana_horas_acumuladas?: number;
  semana_dias_acumulados?: number;
}

export interface BreakScheduleOverride {
  id: string;
  biometric_user_id?: string | null;
  shift_id?: string | null;
  fecha: string;
  tipo: 'picnic' | 'comida';
  hora_inicio_autorizada: string;
  hora_fin_autorizada: string;
  minutos_autorizados?: number | null;
  motivo: string;
  status: 'aprobado' | 'pendiente' | 'rechazado';
  autorizado_por: string;
  rol_autorizador: string;
  aprobado_at?: string | null;
  created_at?: string;
  updated_at?: string;
  employee_name?: string | null;
  employee_pin?: string | null;
  shift_name?: string | null;
}

export type SummaryStatus = 'normal' | 'retardo' | 'falta' | 'incidencia' | 'dia_libre' | 'justificado' | 'festivo' | 'festivo_laborado';

export interface AttendanceSummary {
  id: string;
  fecha: string; // YYYY-MM-DD
  employee_pin: string;
  employee_name: string;
  shift_name: string;
  entrada: string | null;
  salida: string | null;
  horas_trabajadas: number;
  horas_comida?: number;
  horas_extra?: number;
  horas_extra_dobles?: number;
  horas_extra_triples?: number;
  es_festivo?: boolean;
  salida_automatica_aplicada?: boolean;
  retardo_minutos: number;
  status: SummaryStatus;
  incident_id?: string | null;
  tipo_incidencia?: string | null;
  numero_incapacidad_imss?: string | null;
  con_goce_sueldo?: boolean | null;
  notes: string | null;
}

export interface DashboardMetrics {
  totalPunchesToday: number;
  punctualityRate: number;
  latePunchesToday: number;
  absencesToday: number;
  onTimeToday?: number;
  incidentsToday?: number;
  totalHoursWorkedToday?: number;
  totalOvertimeHoursToday?: number;
  totalLateMinutesToday?: number;
  activeDevicesCount: number;
  totalDevicesCount: number;
  activeEmployeesCount: number;
  peakHour?: string;
  hourlyPunches: { hour: string; count: number; onTime: number; late: number }[];
  weeklyTrend?: {
    date: string;
    day: string;
    punches: number;
    punctualityRate: number;
    onTime: number;
    late: number;
    absences: number;
    incidents: number;
    evaluated: number;
  }[];
  attendanceBreakdown?: {
    name: string;
    count: number;
    color: string;
    percentage: number;
  }[];
  biometricHealth?: {
    totalUsers: number;
    usersWithFp: number;
    usersWithoutFp: number;
    totalFingerprints: number;
    coverageRate: number;
  };
}

export type AppRole = 'superadmin' | 'admin' | 'rh' | 'supervisor' | 'auditor' | 'consulta' | 'custom' | string;

export interface AuthUser {
  id: string;
  username: string;
  full_name: string;
  role: AppRole;
  is_active?: boolean;
  is_superadmin?: boolean;
  can_view_sensitive?: boolean;
  permissions?: Record<string, string[]>;
  last_login_at?: string | null;
}

export interface SystemUser {
  id: string;
  username: string;
  full_name: string;
  role: AppRole;
  is_active: boolean;
  is_superadmin: boolean;
  can_view_sensitive: boolean;
  permissions: Record<string, string[]>;
  last_login_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface SystemUserCreate {
  username: string;
  password: string;
  full_name: string;
  role: AppRole;
  is_active?: boolean;
  can_view_sensitive?: boolean;
  permissions?: Record<string, string[]>;
}

export interface SystemUserUpdate {
  full_name?: string;
  role?: AppRole;
  password?: string;
  is_active?: boolean;
  can_view_sensitive?: boolean;
  permissions?: Record<string, string[]>;
}

export interface APIKey {
  id: string;
  user_id: string;
  name: string;
  key_prefix: string;
  scopes?: string[] | null;
  is_active: boolean;
  expires_at?: string | null;
  last_used_at?: string | null;
  created_at: string;
}

export interface APIKeyCreate {
  name: string;
  scopes?: string[];
  expires_in_days?: number;
}

export interface APIKeyCreated extends APIKey {
  plain_key: string;
}

export interface RoleCatalog {
  sections: string[];
  actions: string[];
  roles: Record<string, Record<string, string[]>>;
  section_descriptions: Record<string, string>;
}

export interface LoginResponse {
  access_token: string;
  token_type: string;
  expires_in: number;
  user: AuthUser;
}

export interface WebSocketPunchEvent {
  event: 'ATTENDANCE_PUNCH';
  data: AttendancePunch;
}

export interface WebSocketDeviceEvent {
  event: 'DEVICE_STATUS';
  data: {
    device_id: string;
    sn: string;
    status: DeviceStatus;
    last_seen: string;
  };
}

export interface WebSocketFingerprintEvent {
  event: 'FINGERPRINT_ENROLLED';
  data: {
    pin: string;
    fid: number;
    device_sn: string;
    valid?: number;
  };
}

export interface WebSocketUsersSyncedEvent {
  event: 'USERS_SYNCED';
  data: {
    count: number;
    device_sn: string;
  };
}

export interface WebSocketEnrollCommandEvent {
  event: 'ENROLL_COMMAND_CONFIRMED';
  data: {
    cmd_id: number;
    return_code: number;
    device_sn: string;
    is_success: boolean;
  };
}

export type WebSocketEvent =
  | WebSocketPunchEvent
  | WebSocketDeviceEvent
  | WebSocketFingerprintEvent
  | WebSocketUsersSyncedEvent
  | WebSocketEnrollCommandEvent;

// ==========================================
// Checadas Manuales y Auditoría
// ==========================================

export interface AttendanceManualCreate {
  pin: string;
  punch_time: string; // ISO format
  status: number;     // 0=Entrada, 1=Salida, 2=Salida Comida, 3=Regreso Comida
  manual_reason: string;
}

export interface AttendanceManualUpdate {
  punch_time?: string;
  status?: number;
  manual_reason: string;
}

// ==========================================
// Periodos de Nómina y Cierres Quincenales/Semanales
// ==========================================

export type PayrollPeriodType = 'semanal' | 'quincenal' | 'catorcenal' | 'mensual';
export type PayrollPeriodStatus = 'abierto' | 'cerrado' | 'enviado';

export interface PayrollPeriod {
  id: string;
  nombre: string;
  tipo: PayrollPeriodType;
  fecha_inicio: string;
  fecha_fin: string;
  status: PayrollPeriodStatus;
  cerrado_por?: string | null;
  cerrado_at?: string | null;
  notas?: string | null;
  version?: number;
  motivo_reapertura?: string | null;
  reabierto_por?: string | null;
  reabierto_at?: string | null;
  enviado_at?: string | null;
  created_at?: string;
  updated_at?: string;
}

export interface PayrollPeriodCreate {
  nombre: string;
  tipo: PayrollPeriodType;
  fecha_inicio: string;
  fecha_fin: string;
  notas?: string | null;
}

export interface PayrollEmployeeConsolidated {
  user_id?: string | null;
  pin: string;
  numero_trabajador?: string | null;
  employee_name: string;
  rfc?: string | null;
  curp?: string | null;
  nss_imss?: string | null;
  salario_diario?: number;
  salario_diario_cotizacion?: number;
  dias_trabajados: number;
  dias_descanso: number;
  dias_festivos: number;
  dias_festivos_laborados: number;
  faltas: number;
  faltas_injustificadas?: number;
  faltas_justificadas?: number;
  incapacidades?: number;
  vacaciones?: number;
  permisos?: number;
  retardos: number;
  retardo_minutos_total: number;
  incidencias: number;
  horas_trabajadas_total: number;
  horas_comida_total: number;
  horas_extra_dobles_total: number;
  horas_extra_triples_total: number;
  dias_pagaderos: number;
}

export interface PayrollPeriodDetail {
  period: PayrollPeriod;
  employees: PayrollEmployeeConsolidated[];
  totales: {
    total_colaboradores: number;
    total_horas_trabajadas: number;
    total_horas_extra_dobles: number;
    total_horas_extra_triples: number;
    total_faltas: number;
    total_retardos: number;
    total_incapacidades?: number;
    total_vacaciones?: number;
    total_faltas_justificadas?: number;
    total_permisos?: number;
  };
}

export interface IncidentCatalogItem {
  codigo: string;
  nombre: string;
  categoria: string;
  es_default: boolean;
  descripcion: string;
  con_goce_sueldo: boolean;
  descuenta_septimo_dia: boolean;
  es_incapacidad: boolean;
  requiere_folio_imss: boolean;
  ramo_seguro_default?: string | null;
  porcentaje_subsidio?: number | null;
  codigo_contpaqi: string;
  codigo_noi: string;
}

export interface EmployeeIncident {
  id: string;
  biometric_user_id: string;
  employee_pin: string;
  employee_name?: string | null;
  tipo_incidencia: string;
  fecha_inicio: string;
  fecha_fin: string;
  dias_duracion: number;
  dias_laborales?: number;
  dias_naturales?: number;
  dias_descanso?: number;
  dias_festivos?: number;
  numero_incapacidad_imss?: string | null;
  ramo_seguro?: string | null;
  control_incapacidad?: string | null;
  porcentaje_subsidio?: number | null;
  con_goce_sueldo: boolean;
  descuenta_septimo_dia: boolean;
  motivo: string;
  diagnostico?: string | null;
  observaciones?: string | null;
  status: 'aprobado' | 'pendiente' | 'cancelado';
  registrado_por: string;
  aprobado_por?: string | null;
  created_at: string;
  updated_at: string;
}

export interface EmployeeIncidentCreate {
  biometric_user_id: string;
  tipo_incidencia: string;
  fecha_inicio: string;
  fecha_fin: string;
  numero_incapacidad_imss?: string | null;
  ramo_seguro?: string | null;
  control_incapacidad?: string | null;
  porcentaje_subsidio?: number | null;
  con_goce_sueldo?: boolean | null;
  descuenta_septimo_dia?: boolean | null;
  motivo: string;
  diagnostico?: string | null;
  observaciones?: string | null;
  status?: string;
}

export interface IncidentDayDetail {
  fecha: string;
  dia_semana: number;
  dia_nombre: string;
  es_laboral: boolean;
  es_descanso: boolean;
  es_festivo: boolean;
  concepto: 'laboral' | 'descanso' | 'festivo';
}

export interface IncidentDaysCalculationResponse {
  biometric_user_id: string;
  employee_pin: string;
  employee_name?: string | null;
  turno_nombre?: string | null;
  dias_laborales_semana: number[];
  fecha_inicio: string;
  fecha_fin: string;
  dias_totales: number;
  dias_laborales: number;
  dias_descanso: number;
  dias_festivos: number;
  dias_efectivos: number;
  saldo_vacaciones_disponible?: number | null;
  saldo_restante_estimado?: number | null;
  desglose: IncidentDayDetail[];
}

// ==========================================
// Control de Vacaciones Enterprise
// ==========================================

export interface VacationPeriodLedger {
  numero_periodo: number;
  fecha_inicio_periodo: string;
  fecha_fin_periodo: string;
  dias_derecho: number;
  dias_disfrutados: number;
  dias_saldo: number;
  estado_periodo: 'vigente' | 'prescrito' | 'agotado';
}

export interface EmployeeVacationSummaryItem {
  biometric_user_id: string;
  employee_pin: string;
  employee_name: string;
  numero_trabajador?: string | null;
  fecha_alta?: string | null;
  antiguedad_anios: number;
  antiguedad_meses: number;
  antiguedad_dias: number;
  antiguedad_texto: string;
  dias_totales_derecho: number;
  dias_disfrutados: number;
  dias_pendientes: number;
  saldo_disponible: number;
  proximo_aniversario?: string | null;
  dias_hasta_aniversario?: number | null;
  salario_diario?: number | null;
  prima_vacacional_estimada?: number | null;
  turno_nombre?: string | null;
  dias_laborales_semana: number[];
  is_active: boolean;
}

export interface EmployeeVacationLedgerResponse extends EmployeeVacationSummaryItem {
  periodos: VacationPeriodLedger[];
  historial_vacaciones: Array<{
    id: string;
    fecha_inicio: string;
    fecha_fin: string;
    dias_duracion: number;
    dias_laborales?: number;
    dias_naturales?: number;
    dias_descanso?: number;
    dias_festivos?: number;
    motivo: string;
    status: string;
    registrado_por: string;
    aprobado_por?: string | null;
    created_at?: string | null;
  }>;
}

export interface CompanyVacationsSummary {
  total_colaboradores_activos: number;
  total_dias_disponibles_plantilla: number;
  total_dias_disfrutados_anio: number;
  colaboradores_vacaciones_hoy: number;
  solicitudes_pendientes: number;
  colaboradores_proximo_aniversario: number;
}

export interface VacationRequestCreate {
  biometric_user_id: string;
  fecha_inicio: string;
  fecha_fin: string;
  motivo: string;
  observaciones?: string | null;
}

// ==========================================
// User & Vacation Mass Import Types
// ==========================================

export interface UserImportRow {
  pin: string;
  nombre_completo?: string;
  nombres?: string;
  apellido_paterno?: string;
  apellido_materno?: string;
  numero_trabajador?: string;
  fecha_alta?: string;
  turno?: string;
  salario_diario?: number;
  salario_diario_cotizacion?: number;
  curp?: string;
  rfc?: string;
  nss_imss?: string;
  fecha_nacimiento?: string;
  card?: string;
  direccion_calle?: string;
  colonia?: string;
  codigo_postal?: string;
  municipio_alcaldia?: string;
  estado?: string;
  device_id?: string;
}

export interface UserImportRequest {
  users: UserImportRow[];
  default_device_id?: string;
  mode?: 'upsert' | 'create_only';
}

export interface UserImportResultItem {
  pin: string;
  name?: string | null;
  action: 'creado' | 'actualizado' | 'omitido' | 'error';
  success: boolean;
  message: string;
}

export interface UserImportResponse {
  total_procesados: number;
  creados: number;
  actualizados: number;
  errores: number;
  detalles: UserImportResultItem[];
}

export interface VacationInitialBalanceItem {
  pin?: string;
  numero_trabajador?: string;
  dias_saldo_restante: number;
  dias_disfrutados_previos?: number;
  fecha_corte?: string;
  observaciones?: string;
}

export interface VacationImportRequest {
  items: VacationInitialBalanceItem[];
  fecha_corte_default?: string;
}

export interface VacationImportResultItem {
  pin: string;
  employee_name?: string | null;
  success: boolean;
  dias_saldo_asignado?: number | null;
  dias_disfrutados_historicos?: number | null;
  mensaje: string;
}

export interface VacationImportResponse {
  total_procesados: number;
  actualizados: number;
  errores: number;
  detalles: VacationImportResultItem[];
}


