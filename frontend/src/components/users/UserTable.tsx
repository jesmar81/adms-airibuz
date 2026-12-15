import React from 'react';
import { Fingerprint, Shield, Trash2, Edit2, Clock, CalendarClock } from 'lucide-react';
import {
  Table,
  TableHeader,
  TableBody,
  TableHead,
  TableRow,
  TableCell,
} from '@/components/ui/table';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import { Avatar, AvatarImage, AvatarFallback } from '@/components/ui/avatar';
import { PermissionGate } from '@/components/common/PermissionGate';
import type { BiometricUser } from '@/types';

interface UserTableProps {
  users: BiometricUser[];
  onEnrollFingerprint: (user: BiometricUser) => void;
  onEditUser: (user: BiometricUser) => void;
  onDeleteUser: (user: BiometricUser) => void;
  onAssignShift?: (user: BiometricUser) => void;
}

export const UserTable: React.FC<UserTableProps> = ({
  users,
  onEnrollFingerprint,
  onEditUser,
  onDeleteUser,
  onAssignShift,
}) => {
  const getInitials = (name: string) => {
    const parts = name.trim().split(' ');
    if (parts.length >= 2) {
      return (parts[0][0] + parts[1][0]).toUpperCase();
    }
    return name.substring(0, 2).toUpperCase();
  };

  return (
    <div className="rounded-xl border border-border/80 bg-card overflow-hidden shadow-sm">
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead>Trabajador</TableHead>
            <TableHead>PIN Reloj</TableHead>
            <TableHead>Turno / Horario</TableHead>
            <TableHead>Fiscal / IMSS (México)</TableHead>
            <TableHead>Rol / Privilegio</TableHead>
            <TableHead>Tarjeta RFID</TableHead>
            <TableHead className="text-center">Huellas (SilkID)</TableHead>
            <TableHead>Estado</TableHead>
            <TableHead className="text-right">Acciones</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {users.length === 0 ? (
            <TableRow>
              <TableCell colSpan={9} className="h-32 text-center text-muted-foreground text-xs">
                No se encontraron trabajadores registrados con los filtros actuales.
              </TableCell>
            </TableRow>
          ) : (
            users.map(user => {
              const isSuperAdmin = user.priv === 14;
              const hasFp = user.fingerprints_count > 0;

              return (
                <TableRow key={user.id} className="hover:bg-muted/30">
                  {/* Worker with Avatar, Photo, Name, No. Trabajador */}
                  <TableCell>
                    <div className="flex items-center space-x-3">
                      <Avatar className="h-9 w-9 border border-border shrink-0">
                        {user.photo ? (
                          <AvatarImage src={user.photo} alt={user.name} />
                        ) : null}
                        <AvatarFallback className="text-xs font-bold bg-muted/60 text-foreground">
                          {getInitials(user.name)}
                        </AvatarFallback>
                      </Avatar>
                      <div className="flex flex-col min-w-0">
                        <span className="font-semibold text-foreground text-sm leading-tight truncate">
                          {user.nombres
                            ? `${user.nombres} ${user.apellido_paterno || ''} ${user.apellido_materno || ''}`.trim()
                            : (user.nombre_reloj || user.name)}
                        </span>
                        <div className="flex flex-wrap items-center gap-1.5 mt-0.5">
                          {user.numero_trabajador ? (
                            <span className="inline-flex items-center px-1.5 py-0.2 rounded text-[10px] font-mono font-medium bg-primary/10 text-primary border border-primary/20">
                              #{user.numero_trabajador}
                            </span>
                          ) : (
                            <span className="text-[10px] text-muted-foreground font-mono">
                              ID: {user.id.substring(0, 8)}
                            </span>
                          )}
                          <span
                            title="Nombre tal como está registrado y se proyecta en la pantalla del reloj SilkFP-100TA"
                            className="inline-flex items-center gap-1 px-1.5 py-0.2 rounded text-[10px] font-mono text-muted-foreground bg-muted/60 border border-border/50 truncate max-w-[210px]"
                          >
                            <span className="text-primary/80 font-sans font-semibold text-[9px]">RELOJ:</span>
                            <span className="truncate">{user.nombre_reloj || user.name}</span>
                          </span>
                        </div>
                      </div>
                    </div>
                  </TableCell>

                  {/* PIN in clock */}
                  <TableCell className="font-mono text-xs font-bold text-foreground">
                    <span className="px-2 py-0.5 rounded bg-muted/60 border border-border/60">
                      {user.pin}
                    </span>
                  </TableCell>

                  {/* Turno / Horario Asignado */}
                  <TableCell>
                    {onAssignShift ? (
                      <button
                        type="button"
                        onClick={() => onAssignShift(user)}
                        className="group flex items-center gap-1.5 px-2 py-1 rounded-md text-xs font-medium border border-border/70 bg-muted/30 hover:bg-primary/10 hover:border-primary/40 transition-colors text-left"
                        title="Haz clic para asignar o cambiar turno laboral"
                      >
                        <Clock className="h-3.5 w-3.5 text-primary shrink-0 group-hover:scale-110 transition-transform" />
                        <span className="truncate max-w-[140px] font-semibold text-foreground">
                          {user.shift_name || 'Turno General'}
                        </span>
                      </button>
                    ) : (
                      <span className="inline-flex items-center gap-1.5 px-2 py-1 rounded-md text-xs font-medium text-foreground bg-muted/30">
                        <Clock className="h-3.5 w-3.5 text-primary shrink-0" />
                        {user.shift_name || 'Turno General'}
                      </span>
                    )}
                  </TableCell>

                  {/* Mexican Fiscal & IMSS profile */}
                  <TableCell>
                    <div className="flex flex-col space-y-0.5 text-[11px] font-mono">
                      {user.rfc ? (
                        <div className="flex items-center gap-1 text-foreground">
                          <span className="text-muted-foreground text-[10px]">RFC:</span>
                          <span className="font-semibold">{user.rfc}</span>
                        </div>
                      ) : null}

                      {user.curp ? (
                        <div className="flex items-center gap-1 text-muted-foreground">
                          <span className="text-[10px]">CURP:</span>
                          <span className="text-[10px] truncate max-w-[130px]" title={user.curp}>
                            {user.curp}
                          </span>
                        </div>
                      ) : null}

                      {user.nss_imss ? (
                        <div className="flex items-center gap-1 text-muted-foreground">
                          <span className="text-[10px]">NSS:</span>
                          <span>{user.nss_imss}</span>
                        </div>
                      ) : null}

                      {!user.rfc && !user.curp && !user.nss_imss && (
                        <span className="text-muted-foreground/60 italic text-[11px]">Sin datos fiscales</span>
                      )}
                    </div>
                  </TableCell>

                  {/* Privilege */}
                  <TableCell>
                    {isSuperAdmin ? (
                      <Badge variant="warning" className="text-[10px] flex items-center gap-1 w-fit">
                        <Shield className="h-3 w-3" />
                        SuperAdmin
                      </Badge>
                    ) : (
                      <Badge variant="outline" className="text-[10px] text-muted-foreground font-normal w-fit">
                        Empleado
                      </Badge>
                    )}
                  </TableCell>

                  {/* RFID */}
                  <TableCell className="font-mono text-xs text-muted-foreground">
                    {user.card || '—'}
                  </TableCell>

                  {/* Fingerprints */}
                  <TableCell className="text-center">
                    <div className="flex flex-col items-center justify-center">
                      <div className="flex items-center gap-1 font-mono text-xs">
                        <Fingerprint className={`h-4 w-4 ${hasFp ? 'text-emerald-400' : 'text-muted-foreground/40'}`} />
                        <span className={hasFp ? 'font-bold text-emerald-400' : 'text-muted-foreground'}>
                          {user.fingerprints_count}
                        </span>
                      </div>
                      {user.enrolled_fids.length > 0 && (
                        <span className="text-[9px] text-muted-foreground font-mono">
                          FID: {user.enrolled_fids.join(', ')}
                        </span>
                      )}
                    </div>
                  </TableCell>

                  {/* Status */}
                  <TableCell>
                    {user.is_active ? (
                      <Badge variant="success" className="text-[10px] font-medium">
                        Activo
                      </Badge>
                    ) : (
                      <div className="flex flex-col space-y-0.5">
                        <Badge variant="destructive" className="text-[10px] font-medium w-fit">
                          Baja
                        </Badge>
                        {user.motivo_baja_label && (
                          <span className="text-[9px] text-rose-400/80 truncate max-w-[100px]" title={user.motivo_baja_label}>
                            {user.motivo_baja_label}
                          </span>
                        )}
                      </div>
                    )}
                  </TableCell>

                  {/* Actions */}
                  <TableCell className="text-right">
                    <div className="flex items-center justify-end space-x-1">
                      {onAssignShift && (
                        <PermissionGate section="schedules" action="update">
                          <Button
                            size="sm"
                            variant="ghost"
                            onClick={() => onAssignShift(user)}
                            className="h-7 px-2 text-xs text-primary hover:bg-primary/10"
                            title="Asignar horario de turno a este trabajador"
                          >
                            <CalendarClock className="h-3 w-3 mr-1" />
                            Turno
                          </Button>
                        </PermissionGate>
                      )}
                      <PermissionGate section="employees" action="update">
                        <Button
                          size="sm"
                          variant="outline"
                          onClick={() => onEnrollFingerprint(user)}
                          className="h-7 px-2 text-xs border-emerald-500/30 text-emerald-400 hover:bg-emerald-500/10"
                          title="Enrolar huella digital en sensor SilkID"
                        >
                          <Fingerprint className="h-3 w-3 mr-1" />
                          Enrolar
                        </Button>
                        <Button
                          size="sm"
                          variant="ghost"
                          onClick={() => onEditUser(user)}
                          className="h-7 px-2 text-xs text-foreground hover:bg-muted"
                          title="Editar ficha laboral y datos de México"
                        >
                          <Edit2 className="h-3 w-3 mr-1" />
                          Editar
                        </Button>
                      </PermissionGate>
                      <PermissionGate section="employees" action="delete">
                        <Button
                          size="icon"
                          variant="ghost"
                          onClick={() => onDeleteUser(user)}
                          className="h-7 w-7 text-muted-foreground hover:text-rose-400"
                          title="Dar de baja en base de datos y reloj"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </Button>
                      </PermissionGate>
                    </div>
                  </TableCell>
                </TableRow>
              );
            })
          )}
        </TableBody>
      </Table>
    </div>
  );
};
