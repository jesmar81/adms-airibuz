import React, { useState, useEffect, useRef } from 'react';
import { fechaMx } from '@/lib/utils';
import { UserPlus, UserCheck, Shield, Calendar, MapPin, DollarSign, Building2, AlertCircle, Camera, Upload, X, Trash2, Clock, RotateCcw } from 'lucide-react';
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription, DialogFooter } from '@/components/ui/dialog';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Avatar, AvatarImage, AvatarFallback } from '@/components/ui/avatar';
import { Tabs, TabsList, TabsTrigger, TabsContent } from '@/components/ui/tabs';
import { createUser, updateUser } from '@/api/users';
import { getShifts, assignShift } from '@/api/shifts';
import type { BiometricUser, Device, Shift } from '@/types';

const ESTADOS_MEXICO = [
  'Aguascalientes',
  'Baja California',
  'Baja California Sur',
  'Campeche',
  'Chiapas',
  'Chihuahua',
  'Ciudad de México',
  'Coahuila',
  'Colima',
  'Durango',
  'Estado de México',
  'Guanajuato',
  'Guerrero',
  'Hidalgo',
  'Jalisco',
  'Michoacán',
  'Morelos',
  'Nayarit',
  'Nuevo León',
  'Oaxaca',
  'Puebla',
  'Querétaro',
  'Quintana Roo',
  'San Luis Potosí',
  'Sinaloa',
  'Sonora',
  'Tabasco',
  'Tamaulipas',
  'Tlaxcala',
  'Veracruz',
  'Yucatán',
  'Zacatecas',
];

const MOTIVOS_BAJA_IMSS = [
  { value: 1, label: '1 - Término de contrato' },
  { value: 2, label: '2 - Separación voluntaria' },
  { value: 3, label: '3 - Abandono de empleo' },
  { value: 4, label: '4 - Defunción' },
  { value: 5, label: '5 - Clausura' },
  { value: 6, label: '6 - Otras' },
  { value: 7, label: '7 - Ausentismo' },
  { value: 8, label: '8 - Rescisión de contrato' },
  { value: 9, label: '9 - Jubilación' },
  { value: 10, label: '10 - Pensión' },
];

interface UserFormModalProps {
  devices: Device[];
  user?: BiometricUser | null;
  initialDeviceId?: string;
  open: boolean;
  onClose: () => void;
  onSuccess?: () => void;
}

export const UserFormModal: React.FC<UserFormModalProps> = ({
  devices,
  user,
  initialDeviceId,
  open,
  onClose,
  onSuccess,
}) => {
  const isEditing = !!user;
  const [activeTab, setActiveTab] = useState('general');
  const fileInputRef = useRef<HTMLInputElement>(null);

  // Tab 1: General & Terminal
  const [pin, setPin] = useState('');
  const [deviceId, setDeviceId] = useState('');
  const [numeroTrabajador, setNumeroTrabajador] = useState('');
  const [puesto, setPuesto] = useState('');
  const [nombres, setNombres] = useState('');
  const [apellidoPaterno, setApellidoPaterno] = useState('');
  const [apellidoMaterno, setApellidoMaterno] = useState('');
  const [nombreReloj, setNombreReloj] = useState('');
  const [isNombreRelojCustom, setIsNombreRelojCustom] = useState(false);
  const [priv, setPriv] = useState<number>(0);
  const [card, setCard] = useState('');
  const [passwd, setPasswd] = useState('');
  const [photo, setPhoto] = useState<string>('');
  const [shiftId, setShiftId] = useState<string>('');
  const [shiftsList, setShiftsList] = useState<Shift[]>([]);

  // Tab 2: IMSS & Fiscal
  const [curp, setCurp] = useState('');
  const [rfc, setRfc] = useState('');
  const [nssImss, setNssImss] = useState('');
  const [fechaNacimiento, setFechaNacimiento] = useState('');
  const [fechaAlta, setFechaAlta] = useState('');
  const [fechaBaja, setFechaBaja] = useState('');
  const [motivoBaja, setMotivoBaja] = useState<number | ''>('');

  // Tab 3: Dirección México
  const [direccionCalle, setDireccionCalle] = useState('');
  const [colonia, setColonia] = useState('');
  const [codigoPostal, setCodigoPostal] = useState('');
  const [municipioAlcaldia, setMunicipioAlcaldia] = useState('');
  const [estado, setEstado] = useState('');

  // Tab 4: Salarios
  const [salarioDiario, setSalarioDiario] = useState<string>('');
  const [salarioDiarioCotizacion, setSalarioDiarioCotizacion] = useState<string>('');
  const [fechaUltimoCambioSalario, setFechaUltimoCambioSalario] = useState('');

  const [isSubmitting, setIsSubmitting] = useState(false);
  const [error, setError] = useState('');

  // Función para autocalcular el nombre que irá al reloj checador
  const computeAutoClockName = (nom: string, pat: string, mat: string) => {
    return [nom.trim(), pat.trim(), mat.trim()].filter(Boolean).join(' ').toUpperCase();
  };

  const handleNombresChange = (val: string) => {
    setNombres(val);
    if (!isNombreRelojCustom) {
      setNombreReloj(computeAutoClockName(val, apellidoPaterno, apellidoMaterno));
    }
  };

  const handleApellidoPaternoChange = (val: string) => {
    setApellidoPaterno(val);
    if (!isNombreRelojCustom) {
      setNombreReloj(computeAutoClockName(nombres, val, apellidoMaterno));
    }
  };

  const handleApellidoMaternoChange = (val: string) => {
    setApellidoMaterno(val);
    if (!isNombreRelojCustom) {
      setNombreReloj(computeAutoClockName(nombres, apellidoPaterno, val));
    }
  };

  const handleNombreRelojChange = (val: string) => {
    setNombreReloj(val);
    setIsNombreRelojCustom(true);
  };

  const handleResetNombreReloj = () => {
    const auto = computeAutoClockName(nombres, apellidoPaterno, apellidoMaterno);
    setNombreReloj(auto);
    setIsNombreRelojCustom(false);
  };

  // Populate or reset form when modal opens or user changes
  useEffect(() => {
    getShifts().then(shifts => {
      setShiftsList(shifts);
      if (user?.shift_id) {
        setShiftId(user.shift_id);
      } else if (!user && shifts.length > 0) {
        setShiftId(shifts[0].id);
      }
    }).catch(console.error);

    if (user) {
      const curNom = user.nombres || '';
      const curPat = user.apellido_paterno || '';
      const curMat = user.apellido_materno || '';
      const curReloj = user.nombre_reloj || user.name || '';

      setPin(user.pin || '');
      setDeviceId(user.device_id || devices[0]?.id || '');
      setNumeroTrabajador(user.numero_trabajador || '');
      setPuesto(user.puesto || '');
      setNombres(curNom || user.name || '');
      setApellidoPaterno(curPat);
      setApellidoMaterno(curMat);
      setNombreReloj(curReloj);

      const autoComputed = computeAutoClockName(curNom, curPat, curMat);
      setIsNombreRelojCustom(Boolean(curReloj && autoComputed && curReloj !== autoComputed));

      setPriv(user.priv ?? 0);
      setCard(user.card || '');
      setPasswd(user.passwd || '');
      setPhoto(user.photo || '');
      setShiftId(user.shift_id || '');

      setCurp(user.curp || '');
      setRfc(user.rfc || '');
      setNssImss(user.nss_imss || '');
      setFechaNacimiento(user.fecha_nacimiento ? user.fecha_nacimiento.substring(0, 10) : '');
      setFechaAlta(user.fecha_alta ? user.fecha_alta.substring(0, 10) : '');
      setFechaBaja(user.fecha_baja ? user.fecha_baja.substring(0, 10) : '');
      setMotivoBaja(user.motivo_baja ?? '');

      setDireccionCalle(user.direccion_calle || '');
      setColonia(user.colonia || '');
      setCodigoPostal(user.codigo_postal || '');
      setMunicipioAlcaldia(user.municipio_alcaldia || '');
      setEstado(user.estado || '');

      setSalarioDiario(user.salario_diario !== undefined && user.salario_diario !== null ? String(user.salario_diario) : '');
      setSalarioDiarioCotizacion(user.salario_diario_cotizacion !== undefined && user.salario_diario_cotizacion !== null ? String(user.salario_diario_cotizacion) : '');
      setFechaUltimoCambioSalario(user.fecha_ultimo_cambio_salario ? user.fecha_ultimo_cambio_salario.substring(0, 10) : '');
    } else {
      setPin('');
      setDeviceId(initialDeviceId || devices[0]?.id || '');
      setNumeroTrabajador('');
      setPuesto('');
      setNombres('');
      setApellidoPaterno('');
      setApellidoMaterno('');
      setNombreReloj('');
      setIsNombreRelojCustom(false);
      setPriv(0);
      setCard('');
      setPasswd('');
      setPhoto('');

      setCurp('');
      setRfc('');
      setNssImss('');
      setFechaNacimiento('');
      setFechaAlta(fechaMx());
      setFechaBaja('');
      setMotivoBaja('');

      setDireccionCalle('');
      setColonia('');
      setCodigoPostal('');
      setMunicipioAlcaldia('');
      setEstado('');

      setSalarioDiario('');
      setSalarioDiarioCotizacion('');
      setFechaUltimoCambioSalario('');
    }
    setError('');
    setActiveTab('general');
  }, [user, open, devices, initialDeviceId]);

  const handlePhotoUpload = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;

    if (!file.type.startsWith('image/')) {
      setError('Por favor selecciona un archivo de imagen válido (JPG, PNG o WEBP).');
      return;
    }

    const reader = new FileReader();
    reader.onload = (event) => {
      const img = new Image();
      img.onload = () => {
        const canvas = document.createElement('canvas');
        const MAX_WIDTH = 320;
        const MAX_HEIGHT = 320;
        let width = img.width;
        let height = img.height;

        if (width > height) {
          if (width > MAX_WIDTH) {
            height *= MAX_WIDTH / width;
            width = MAX_WIDTH;
          }
        } else {
          if (height > MAX_HEIGHT) {
            width *= MAX_HEIGHT / height;
            height = MAX_HEIGHT;
          }
        }

        canvas.width = width;
        canvas.height = height;
        const ctx = canvas.getContext('2d');
        ctx?.drawImage(img, 0, 0, width, height);
        const dataUrl = canvas.toDataURL('image/jpeg', 0.85);
        setPhoto(dataUrl);
      };
      img.src = event.target?.result as string;
    };
    reader.readAsDataURL(file);
  };

  const handleRemovePhoto = () => {
    setPhoto('');
    if (fileInputRef.current) {
      fileInputRef.current.value = '';
    }
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();

    if (!isEditing && !pin.trim()) {
      setError('El PIN del reloj es obligatorio.');
      setActiveTab('general');
      return;
    }

    if (!nombres.trim()) {
      setError('El o los nombres del trabajador son obligatorios.');
      setActiveTab('general');
      return;
    }

    const synthesizedName = computeAutoClockName(nombres, apellidoPaterno, apellidoMaterno);
    const finalClockName = (nombreReloj.trim() || synthesizedName).toUpperCase();

    setIsSubmitting(true);
    setError('');

    try {
      const payload: any = {
        name: finalClockName,
        nombre_reloj: finalClockName,
        numero_trabajador: numeroTrabajador.trim() || undefined,
        puesto: puesto.trim() || undefined,
        nombres: nombres.trim(),
        apellido_paterno: apellidoPaterno.trim() || undefined,
        apellido_materno: apellidoMaterno.trim() || undefined,
        priv,
        card: card.trim() || undefined,
        passwd: passwd.trim() || undefined,
        photo: photo || null,

        curp: curp.trim().toUpperCase() || undefined,
        rfc: rfc.trim().toUpperCase() || undefined,
        nss_imss: nssImss.trim() || undefined,
        fecha_nacimiento: fechaNacimiento || undefined,
        fecha_alta: fechaAlta || undefined,
        fecha_baja: fechaBaja || undefined,
        motivo_baja: motivoBaja !== '' ? Number(motivoBaja) : undefined,

        direccion_calle: direccionCalle.trim() || undefined,
        colonia: colonia.trim() || undefined,
        codigo_postal: codigoPostal.trim() || undefined,
        municipio_alcaldia: municipioAlcaldia.trim() || undefined,
        estado: estado || undefined,

        salario_diario: salarioDiario ? parseFloat(salarioDiario) : undefined,
        salario_diario_cotizacion: salarioDiarioCotizacion ? parseFloat(salarioDiarioCotizacion) : undefined,
        fecha_ultimo_cambio_salario: fechaUltimoCambioSalario || undefined,
      };

      let savedUser: any;
      if (isEditing && user) {
        savedUser = await updateUser(user.id, payload);
      } else {
        payload.pin = pin.trim();
        payload.device_id = deviceId || devices[0]?.id;
        savedUser = await createUser(payload);
      }

      const targetUserId = savedUser?.id || user?.id;
      if (shiftId && targetUserId) {
        try {
          await assignShift({
            user_id: targetUserId,
            shift_id: shiftId,
            start_date: fechaMx(),
            end_date: null,
          });
        } catch (e) {
          console.warn('Error asignando turno en modal usuario:', e);
        }
      }

      onSuccess?.();
      onClose();
    } catch (err: any) {
      setError(err.message || 'Error al guardar los datos del trabajador.');
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <Dialog open={open} onOpenChange={isOpen => !isOpen && onClose()}>
      <DialogContent className="max-w-2xl max-h-[90vh] overflow-y-auto">
        <DialogHeader>
          <div className="flex items-center space-x-2">
            {isEditing ? (
              <UserCheck className="h-5 w-5 text-emerald-400" />
            ) : (
              <UserPlus className="h-5 w-5 text-primary" />
            )}
            <DialogTitle>
              {isEditing ? `Editar Ficha Laboral: ${user?.name}` : 'Alta de Nuevo Trabajador'}
            </DialogTitle>
          </div>
          <DialogDescription>
            {isEditing
              ? 'Actualiza los datos laborales, fotografía, información fiscal y de biometría del trabajador.'
              : 'Registra la información completa del trabajador (México), fotografía de credencial y despacha la sincronización a la terminal.'}
          </DialogDescription>
        </DialogHeader>

        {error && (
          <div className="rounded-lg bg-rose-500/10 p-3 text-xs text-rose-400 border border-rose-500/20 flex items-center gap-2">
            <AlertCircle className="h-4 w-4 shrink-0" />
            <span>{error}</span>
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-4">
          <Tabs value={activeTab} onValueChange={setActiveTab}>
            <TabsList className="grid grid-cols-4 w-full h-10">
              <TabsTrigger value="general" className="text-xs">
                General & Reloj
              </TabsTrigger>
              <TabsTrigger value="fiscal" className="text-xs">
                IMSS & Fiscal
              </TabsTrigger>
              <TabsTrigger value="direccion" className="text-xs">
                Dirección
              </TabsTrigger>
              <TabsTrigger value="salarios" className="text-xs">
                Salarios
              </TabsTrigger>
            </TabsList>

            {/* TAB 1: GENERAL, FOTOGRAFÍA & RELOJ */}
            <TabsContent value="general" className="space-y-4 pt-2">
              {/* Photo Upload Section */}
              <div className="rounded-xl border border-border/80 bg-muted/30 p-3 flex flex-col sm:flex-row items-center gap-4">
                <Avatar className="h-16 w-16 border-2 border-primary/40 shadow-sm shrink-0">
                  {photo ? (
                    <AvatarImage src={photo} alt="Foto del empleado" />
                  ) : null}
                  <AvatarFallback className="text-sm font-bold bg-muted/80 text-foreground flex flex-col items-center justify-center">
                    <Camera className="h-6 w-6 text-muted-foreground/60" />
                  </AvatarFallback>
                </Avatar>

                <div className="flex-1 text-center sm:text-left">
                  <div className="text-xs font-semibold text-foreground">
                    Fotografía del Trabajador (Credencial / Expediente)
                  </div>
                  <div className="text-[11px] text-muted-foreground mt-0.5">
                    Formatos JPG, PNG o WEBP. Se almacena en la base de datos para credenciales y reportes.
                  </div>

                  <div className="flex flex-wrap items-center justify-center sm:justify-start gap-2 mt-2">
                    <input
                      type="file"
                      ref={fileInputRef}
                      accept="image/*"
                      onChange={handlePhotoUpload}
                      className="hidden"
                    />
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      onClick={() => fileInputRef.current?.click()}
                      className="h-7 px-2.5 text-xs flex items-center gap-1.5 border-border hover:bg-muted"
                    >
                      <Upload className="h-3 w-3" />
                      {photo ? 'Cambiar Foto' : 'Subir Fotografía'}
                    </Button>
                    {photo && (
                      <Button
                        type="button"
                        variant="ghost"
                        size="sm"
                        onClick={handleRemovePhoto}
                        className="h-7 px-2 text-xs text-rose-400 hover:text-rose-300 hover:bg-rose-500/10 flex items-center gap-1"
                      >
                        <Trash2 className="h-3 w-3" />
                        Quitar
                      </Button>
                    )}
                  </div>
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label className="text-xs font-semibold text-muted-foreground uppercase tracking-wider mb-1 block">
                    Terminal Asignada *
                  </label>
                  <select
                    value={deviceId}
                    onChange={e => setDeviceId(e.target.value)}
                    disabled={isEditing}
                    className="h-9 w-full rounded-md border border-input bg-card px-2.5 text-xs font-medium text-foreground cursor-pointer focus:outline-none focus:ring-1 focus:ring-primary disabled:opacity-60"
                  >
                    {devices.map(dev => (
                      <option key={dev.id} value={dev.id}>
                        {dev.alias} ({dev.sn})
                      </option>
                    ))}
                  </select>
                </div>

                <div>
                  <label className="text-xs font-semibold text-muted-foreground uppercase tracking-wider mb-1 block">
                    PIN en Reloj Checador *
                  </label>
                  <Input
                    placeholder="Ej. 101"
                    value={pin}
                    onChange={e => setPin(e.target.value)}
                    disabled={isEditing}
                    required
                    className="font-mono text-sm"
                  />
                  {isEditing && (
                    <span className="text-[10px] text-muted-foreground">El PIN es inmutable en el dispositivo SilkFP-100TA.</span>
                  )}
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                <div>
                  <label className="text-xs font-semibold text-muted-foreground uppercase tracking-wider mb-1 block">
                    No. de Trabajador
                  </label>
                  <Input
                    placeholder="Ej. EMP-0284"
                    value={numeroTrabajador}
                    onChange={e => setNumeroTrabajador(e.target.value)}
                    className="font-mono text-sm"
                  />
                  <span className="text-[10px] text-muted-foreground">ID nómina interno.</span>
                </div>

                <div>
                  <label className="text-xs font-semibold text-muted-foreground uppercase tracking-wider mb-1 block">
                    Puesto o categoría
                  </label>
                  <Input
                    placeholder="Ej. Operador de producción"
                    value={puesto}
                    onChange={e => setPuesto(e.target.value)}
                    maxLength={100}
                    className="text-sm"
                  />
                  <span className="text-[10px] text-muted-foreground">Obligatorio en el registro de jornada (STPS).</span>
                </div>

                <div>
                  <label className="text-xs font-semibold text-muted-foreground uppercase tracking-wider mb-1 block">
                    Rol / Privilegio
                  </label>
                  <select
                    value={priv}
                    onChange={e => setPriv(Number(e.target.value))}
                    className="h-9 w-full rounded-md border border-input bg-card px-2.5 text-xs font-medium text-foreground cursor-pointer focus:outline-none focus:ring-1 focus:ring-primary"
                  >
                    <option value={0}>Empleado Normal</option>
                    <option value={14}>SuperAdmin Reloj</option>
                  </select>
                  <span className="text-[10px] text-muted-foreground">Permiso en SilkFP-100TA.</span>
                </div>

                <div>
                  <label className="text-xs font-semibold text-primary uppercase tracking-wider mb-1 block flex items-center gap-1">
                    <Clock className="h-3.5 w-3.5" />
                    Turno / Horario *
                  </label>
                  <select
                    value={shiftId}
                    onChange={e => setShiftId(e.target.value)}
                    className="h-9 w-full rounded-md border border-primary/50 bg-card px-2.5 text-xs font-medium text-foreground cursor-pointer focus:outline-none focus:ring-1 focus:ring-primary"
                  >
                    <option value="">— Seleccionar Turno —</option>
                    {shiftsList.map(s => (
                      <option key={s.id} value={s.id}>
                        {s.nombre} ({s.hora_entrada.substring(0, 5)} - {s.hora_salida.substring(0, 5)}) {s.salida_automatica ? '⚡ Auto' : ''}
                      </option>
                    ))}
                  </select>
                  <span className="text-[10px] text-primary/80">Reglas de comida y salida.</span>
                </div>
              </div>

              <div>
                <label className="text-xs font-semibold text-muted-foreground uppercase tracking-wider mb-1 block">
                  Nombre(s) del Trabajador *
                </label>
                <Input
                  placeholder="Ej. Juan Carlos"
                  value={nombres}
                  onChange={e => handleNombresChange(e.target.value)}
                  required
                />
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label className="text-xs font-semibold text-muted-foreground uppercase tracking-wider mb-1 block">
                    Apellido Paterno
                  </label>
                  <Input
                    placeholder="Ej. Pérez"
                    value={apellidoPaterno}
                    onChange={e => handleApellidoPaternoChange(e.target.value)}
                  />
                </div>

                <div>
                  <label className="text-xs font-semibold text-muted-foreground uppercase tracking-wider mb-1 block">
                    Apellido Materno
                  </label>
                  <Input
                    placeholder="Ej. Gómez"
                    value={apellidoMaterno}
                    onChange={e => handleApellidoMaternoChange(e.target.value)}
                  />
                </div>
              </div>

              {/* Campo especial: Nombre en Reloj Checador (Concatenado para Terminal) */}
              <div className="rounded-lg border border-primary/20 bg-primary/5 p-3 space-y-2">
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-1.5">
                    <Clock className="h-4 w-4 text-primary" />
                    <label className="text-xs font-bold text-foreground">
                      Nombre en Reloj Checador (Concatenado para Terminal Física) *
                    </label>
                  </div>
                  <div className="flex items-center gap-2">
                    <span className={`text-[10px] font-mono px-1.5 py-0.5 rounded ${
                      nombreReloj.length > 24 
                        ? 'bg-amber-500/20 text-amber-400 font-semibold' 
                        : 'text-muted-foreground bg-muted/60'
                    }`}>
                      {nombreReloj.length} / 24 car. {nombreReloj.length > 24 ? '(pantalla SilkFP suele truncar a 24)' : ''}
                    </span>
                    {isNombreRelojCustom && (
                      <button
                        type="button"
                        onClick={handleResetNombreReloj}
                        className="text-[10px] text-primary hover:underline flex items-center gap-1 cursor-pointer"
                        title="Restablecer concatenación automática"
                      >
                        <RotateCcw className="h-3 w-3" /> Auto-concatenar
                      </button>
                    )}
                  </div>
                </div>

                <Input
                  placeholder="NOMBRE CONCATENADO PARA RELOJ"
                  value={nombreReloj}
                  onChange={e => handleNombreRelojChange(e.target.value)}
                  className="font-mono text-xs font-semibold uppercase bg-background"
                />

                <p className="text-[11px] text-muted-foreground leading-relaxed">
                  Este es el texto exacto que se envía y proyecta en la pantalla del checador SilkFP-100TA. Se autocompleta con 
                  <strong className="text-foreground"> [Nombre(s)] + [Apellido Paterno] + [Apellido Materno]</strong>, manteniendo 
                  separados los datos en base de datos para nómina y expedientes para que no se mezclen.
                </p>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 pt-1">
                <div>
                  <label className="text-xs font-semibold text-muted-foreground uppercase tracking-wider mb-1 block">
                    Tarjeta RFID (Opcional)
                  </label>
                  <Input
                    placeholder="Ej. 0010293441"
                    value={card}
                    onChange={e => setCard(e.target.value)}
                    className="font-mono text-sm"
                  />
                </div>

                <div>
                  <label className="text-xs font-semibold text-muted-foreground uppercase tracking-wider mb-1 block">
                    Contraseña en Reloj (Opcional)
                  </label>
                  <Input
                    type="password"
                    placeholder="1 a 8 dígitos"
                    value={passwd}
                    onChange={e => setPasswd(e.target.value)}
                    maxLength={8}
                    className="font-mono text-sm"
                  />
                </div>
              </div>
            </TabsContent>

            {/* TAB 2: IMSS & FISCAL */}
            <TabsContent value="fiscal" className="space-y-3.5 pt-2">
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                <div>
                  <label className="text-xs font-semibold text-muted-foreground uppercase tracking-wider mb-1 block">
                    RFC (13 caracteres)
                  </label>
                  <Input
                    placeholder="PEGM850612XX1"
                    value={rfc}
                    onChange={e => setRfc(e.target.value.toUpperCase())}
                    maxLength={13}
                    className="font-mono text-sm uppercase"
                  />
                </div>

                <div>
                  <label className="text-xs font-semibold text-muted-foreground uppercase tracking-wider mb-1 block">
                    CURP (18 caracteres)
                  </label>
                  <Input
                    placeholder="PEGM850612HDFRMN03"
                    value={curp}
                    onChange={e => setCurp(e.target.value.toUpperCase())}
                    maxLength={18}
                    className="font-mono text-sm uppercase"
                  />
                </div>

                <div>
                  <label className="text-xs font-semibold text-muted-foreground uppercase tracking-wider mb-1 block">
                    NSS IMSS (11 dígitos)
                  </label>
                  <Input
                    placeholder="12345678901"
                    value={nssImss}
                    onChange={e => setNssImss(e.target.value.replace(/\D/g, ''))}
                    maxLength={11}
                    className="font-mono text-sm"
                  />
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                <div>
                  <label className="text-xs font-semibold text-muted-foreground uppercase tracking-wider mb-1 block">
                    Fecha de Cumpleaños
                  </label>
                  <Input
                    type="date"
                    value={fechaNacimiento}
                    onChange={e => setFechaNacimiento(e.target.value)}
                    className="text-xs"
                  />
                </div>

                <div>
                  <label className="text-xs font-semibold text-muted-foreground uppercase tracking-wider mb-1 block">
                    Fecha de Alta IMSS
                  </label>
                  <Input
                    type="date"
                    value={fechaAlta}
                    onChange={e => setFechaAlta(e.target.value)}
                    className="text-xs"
                  />
                </div>

                <div>
                  <label className="text-xs font-semibold text-muted-foreground uppercase tracking-wider mb-1 block">
                    Fecha de Baja IMSS
                  </label>
                  <Input
                    type="date"
                    value={fechaBaja}
                    onChange={e => setFechaBaja(e.target.value)}
                    className="text-xs"
                  />
                </div>
              </div>

              <div>
                <label className="text-xs font-semibold text-muted-foreground uppercase tracking-wider mb-1 block">
                  Motivo de Baja IMSS (Catálogo Oficial IMSS)
                </label>
                <select
                  value={motivoBaja}
                  onChange={e => setMotivoBaja(e.target.value === '' ? '' : Number(e.target.value))}
                  className="h-9 w-full rounded-md border border-input bg-card px-2.5 text-xs font-medium text-foreground cursor-pointer focus:outline-none focus:ring-1 focus:ring-primary"
                >
                  <option value="">— Sin Baja / Trabajador Activo —</option>
                  {MOTIVOS_BAJA_IMSS.map(m => (
                    <option key={m.value} value={m.value}>
                      {m.label}
                    </option>
                  ))}
                </select>
                <span className="text-[10px] text-muted-foreground mt-0.5 block">
                  Selecciona la clave del motivo de baja según el catálogo oficial del Seguro Social.
                </span>
              </div>
            </TabsContent>

            {/* TAB 3: DIRECCIÓN MÉXICO */}
            <TabsContent value="direccion" className="space-y-3.5 pt-2">
              <div>
                <label className="text-xs font-semibold text-muted-foreground uppercase tracking-wider mb-1 block">
                  Calle y Número (Exterior / Interior)
                </label>
                <Input
                  placeholder="Ej. Av. Reforma 222, Int. 4B"
                  value={direccionCalle}
                  onChange={e => setDireccionCalle(e.target.value)}
                />
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label className="text-xs font-semibold text-muted-foreground uppercase tracking-wider mb-1 block">
                    Colonia / Fraccionamiento
                  </label>
                  <Input
                    placeholder="Ej. Juárez"
                    value={colonia}
                    onChange={e => setColonia(e.target.value)}
                  />
                </div>

                <div>
                  <label className="text-xs font-semibold text-muted-foreground uppercase tracking-wider mb-1 block">
                    Código Postal (5 dígitos)
                  </label>
                  <Input
                    placeholder="Ej. 06600"
                    value={codigoPostal}
                    onChange={e => setCodigoPostal(e.target.value.replace(/\D/g, '').substring(0, 5))}
                    maxLength={5}
                    className="font-mono text-sm"
                  />
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label className="text-xs font-semibold text-muted-foreground uppercase tracking-wider mb-1 block">
                    Municipio o Alcaldía
                  </label>
                  <Input
                    placeholder="Ej. Cuauhtémoc"
                    value={municipioAlcaldia}
                    onChange={e => setMunicipioAlcaldia(e.target.value)}
                  />
                </div>

                <div>
                  <label className="text-xs font-semibold text-muted-foreground uppercase tracking-wider mb-1 block">
                    Estado (República Mexicana)
                  </label>
                  <select
                    value={estado}
                    onChange={e => setEstado(e.target.value)}
                    className="h-9 w-full rounded-md border border-input bg-card px-2.5 text-xs font-medium text-foreground cursor-pointer focus:outline-none focus:ring-1 focus:ring-primary"
                  >
                    <option value="">— Seleccionar Estado —</option>
                    {ESTADOS_MEXICO.map(est => (
                      <option key={est} value={est}>
                        {est}
                      </option>
                    ))}
                  </select>
                </div>
              </div>
            </TabsContent>

            {/* TAB 4: SALARIOS */}
            <TabsContent value="salarios" className="space-y-3.5 pt-2">
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label className="text-xs font-semibold text-muted-foreground uppercase tracking-wider mb-1 block">
                    Salario Diario ($ MXN)
                  </label>
                  <Input
                    type="number"
                    step="0.01"
                    min="0"
                    placeholder="Ej. 350.50"
                    value={salarioDiario}
                    onChange={e => setSalarioDiario(e.target.value)}
                    className="font-mono text-sm"
                  />
                  <span className="text-[10px] text-muted-foreground">Salario base diario convenido con el trabajador.</span>
                </div>

                <div>
                  <label className="text-xs font-semibold text-muted-foreground uppercase tracking-wider mb-1 block">
                    Salario Diario de Cotización (SBC / SDI IMSS)
                  </label>
                  <Input
                    type="number"
                    step="0.01"
                    min="0"
                    placeholder="Ej. 382.45"
                    value={salarioDiarioCotizacion}
                    onChange={e => setSalarioDiarioCotizacion(e.target.value)}
                    className="font-mono text-sm"
                  />
                  <span className="text-[10px] text-muted-foreground">Salario Base de Cotización registrado ante el IMSS.</span>
                </div>
              </div>

              <div>
                <label className="text-xs font-semibold text-muted-foreground uppercase tracking-wider mb-1 block">
                  Fecha del Último Cambio de Salario
                </label>
                <Input
                  type="date"
                  value={fechaUltimoCambioSalario}
                  onChange={e => setFechaUltimoCambioSalario(e.target.value)}
                  className="text-xs max-w-xs"
                />
              </div>
            </TabsContent>
          </Tabs>

          <DialogFooter className="pt-4 border-t border-border/60">
            <Button type="button" variant="ghost" size="sm" onClick={onClose}>
              Cancelar
            </Button>
            <Button type="submit" size="sm" disabled={isSubmitting}>
              {isSubmitting
                ? 'Guardando...'
                : isEditing
                ? 'Actualizar Ficha Laboral'
                : 'Guardar y Sincronizar'}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
};
