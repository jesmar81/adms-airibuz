import React, { useState, useEffect } from 'react';
import {
  ShieldCheck,
  KeyRound,
  UserCheck,
  UserPlus,
  Trash2,
  Edit,
  Copy,
  Check,
  AlertTriangle,
  Lock,
  Eye,
  EyeOff,
  RefreshCw,
  Search,
  Filter,
  CheckCircle2,
  Clock,
  Sparkles,
} from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Badge } from '@/components/ui/badge';
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from '@/components/ui/card';
import {
  Table,
  TableHeader,
  TableBody,
  TableHead,
  TableRow,
  TableCell,
} from '@/components/ui/table';
import { useAuth } from '@/context/AuthContext';
import { MfaAccountCard } from '@/components/security/MfaAccountCard';
import { restablecerMfaUsuario } from '@/api/mfa';
import {
  getSystemUsers,
  createSystemUser,
  updateSystemUser,
  deleteSystemUser,
  getApiKeys,
  createApiKey,
  revokeApiKey,
  changePassword,
  getRolesCatalog,
} from '@/api/security';
import type {
  SystemUser,
  SystemUserCreate,
  SystemUserUpdate,
  APIKey,
  APIKeyCreated,
  RoleCatalog,
  AppRole,
} from '@/types';

export const SecurityPage: React.FC = () => {
  const { user: currentUser, can, isSuperAdmin } = useAuth();
  const [activeTab, setActiveTab] = useState<'users' | 'keys' | 'password'>('users');

  // Catálogo de roles
  const [catalog, setCatalog] = useState<RoleCatalog | null>(null);

  // Estado Usuarios
  const [users, setUsers] = useState<SystemUser[]>([]);
  const [searchQuery, setSearchQuery] = useState('');
  const [roleFilter, setRoleFilter] = useState<string>('all');
  const [isLoadingUsers, setIsLoadingUsers] = useState(false);

  // Modal Usuario (Crear / Editar)
  const [isUserModalOpen, setIsUserModalOpen] = useState(false);
  const [editingUser, setEditingUser] = useState<SystemUser | null>(null);
  const [userForm, setUserForm] = useState({
    username: '',
    password: '',
    full_name: '',
    role: 'consulta' as AppRole,
    is_active: true,
    can_view_sensitive: false,
    permissions: {} as Record<string, string[]>,
  });
  const [userModalError, setUserModalError] = useState<string | null>(null);
  const [isSubmittingUser, setIsSubmittingUser] = useState(false);

  // Estado Llaves API
  const [apiKeys, setApiKeys] = useState<APIKey[]>([]);
  const [isLoadingKeys, setIsLoadingKeys] = useState(false);
  const [isKeyModalOpen, setIsKeyModalOpen] = useState(false);
  const [keyForm, setKeyForm] = useState({
    name: '',
    expires_in_days: 90,
    scopes: ['attendance:read', 'reports:export'],
  });
  const [isSubmittingKey, setIsSubmittingKey] = useState(false);
  const [keyModalError, setKeyModalError] = useState<string | null>(null);

  // Llave recién generada
  const [createdKeyData, setCreatedKeyData] = useState<APIKeyCreated | null>(null);
  const [copiedKey, setCopiedKey] = useState(false);

  // Estado Cambio de Contraseña
  const [passwordForm, setPasswordForm] = useState({
    current_password: '',
    new_password: '',
    confirm_password: '',
  });
  const [passwordStatus, setPasswordStatus] = useState<{ success?: string; error?: string } | null>(null);
  const [isSubmittingPassword, setIsSubmittingPassword] = useState(false);

  // Carga inicial
  useEffect(() => {
    loadCatalog();
    loadUsers();
    loadApiKeys();
  }, []);

  const loadCatalog = async () => {
    try {
      const cat = await getRolesCatalog();
      setCatalog(cat);
    } catch {
      // Ignorar si no tiene permiso
    }
  };

  const loadUsers = async () => {
    setIsLoadingUsers(true);
    try {
      const data = await getSystemUsers({
        search: searchQuery || undefined,
        role: roleFilter !== 'all' ? roleFilter : undefined,
      });
      setUsers(data);
    } catch (err: any) {
      console.error(err);
    } finally {
      setIsLoadingUsers(false);
    }
  };

  const loadApiKeys = async () => {
    setIsLoadingKeys(true);
    try {
      const data = await getApiKeys();
      setApiKeys(data);
    } catch (err: any) {
      console.error(err);
    } finally {
      setIsLoadingKeys(false);
    }
  };

  // ==========================================
  // MANEJO DE USUARIOS
  // ==========================================
  const handleOpenCreateUser = () => {
    setEditingUser(null);
    const defaultPerms = catalog?.roles['consulta'] || {};
    setUserForm({
      username: '',
      password: '',
      full_name: '',
      role: 'consulta',
      is_active: true,
      can_view_sensitive: false,
      permissions: JSON.parse(JSON.stringify(defaultPerms)),
    });
    setUserModalError(null);
    setIsUserModalOpen(true);
  };

  const handleOpenEditUser = (u: SystemUser) => {
    setEditingUser(u);
    setUserForm({
      username: u.username,
      password: '',
      full_name: u.full_name,
      role: u.role,
      is_active: u.is_active,
      can_view_sensitive: u.can_view_sensitive,
      permissions: JSON.parse(JSON.stringify(u.permissions || {})),
    });
    setUserModalError(null);
    setIsUserModalOpen(true);
  };

  const handleRoleChangeInModal = (newRole: AppRole) => {
    const defaultPerms = catalog?.roles[newRole] || {};
    setUserForm(prev => ({
      ...prev,
      role: newRole,
      can_view_sensitive: newRole === 'superadmin' || newRole === 'admin' || newRole === 'rh' ? true : prev.can_view_sensitive,
      permissions: JSON.parse(JSON.stringify(defaultPerms)),
    }));
  };

  const togglePermission = (section: string, action: string) => {
    setUserForm(prev => {
      const currentSectionActs = prev.permissions[section] || [];
      const hasAction = currentSectionActs.includes(action);
      const nextActs = hasAction
        ? currentSectionActs.filter(a => a !== action)
        : [...currentSectionActs, action];

      return {
        ...prev,
        permissions: {
          ...prev.permissions,
          [section]: nextActs,
        },
      };
    });
  };

  const handleSaveUser = async (e: React.FormEvent) => {
    e.preventDefault();
    setUserModalError(null);
    setIsSubmittingUser(true);

    try {
      if (editingUser) {
        const payload: SystemUserUpdate = {
          full_name: userForm.full_name,
          role: userForm.role,
          is_active: userForm.is_active,
          can_view_sensitive: userForm.can_view_sensitive,
          permissions: userForm.permissions,
        };
        if (userForm.password.trim()) {
          payload.password = userForm.password.trim();
        }
        await updateSystemUser(editingUser.id, payload);
      } else {
        const payload: SystemUserCreate = {
          username: userForm.username.trim(),
          password: userForm.password,
          full_name: userForm.full_name.trim(),
          role: userForm.role,
          is_active: userForm.is_active,
          can_view_sensitive: userForm.can_view_sensitive,
          permissions: userForm.permissions,
        };
        await createSystemUser(payload);
      }
      setIsUserModalOpen(false);
      loadUsers();
    } catch (err: any) {
      setUserModalError(err.message || 'Error al guardar usuario');
    } finally {
      setIsSubmittingUser(false);
    }
  };

  const handleResetMfa = async (u: SystemUser) => {
    if (!confirm(`¿Quitar la doble verificación de ${u.username}? Úsalo si perdió su celular y sus códigos de recuperación. Tendrá que configurarla de nuevo al entrar.`)) return;
    try {
      const r = await restablecerMfaUsuario(u.id);
      alert(r.message);
      loadUsers();
    } catch (err: any) {
      alert(err?.data?.detail || err.message || 'Error al restablecer');
    }
  };

  const handleDeleteUser = async (u: SystemUser) => {
    if (!confirm(`¿Está seguro de eliminar al usuario ${u.username}? Esta acción no se puede deshacer.`)) {
      return;
    }
    try {
      await deleteSystemUser(u.id);
      loadUsers();
    } catch (err: any) {
      alert(err.message || 'Error al eliminar usuario');
    }
  };

  // ==========================================
  // MANEJO DE LLAVES API
  // ==========================================
  const handleOpenCreateKey = () => {
    setKeyForm({
      name: '',
      expires_in_days: 90,
      scopes: ['attendance:read', 'reports:export'],
    });
    setKeyModalError(null);
    setIsKeyModalOpen(true);
  };

  const handleSaveKey = async (e: React.FormEvent) => {
    e.preventDefault();
    setKeyModalError(null);
    setIsSubmittingKey(true);

    try {
      const created = await createApiKey({
        name: keyForm.name,
        expires_in_days: keyForm.expires_in_days > 0 ? keyForm.expires_in_days : undefined,
        scopes: keyForm.scopes,
      });
      setIsKeyModalOpen(false);
      setCreatedKeyData(created);
      loadApiKeys();
    } catch (err: any) {
      setKeyModalError(err.message || 'Error al generar Llave API');
    } finally {
      setIsSubmittingKey(false);
    }
  };

  const handleRevokeKey = async (k: APIKey) => {
    if (!confirm(`¿Revocar la Llave API "${k.name}" (${k.key_prefix}...)? Los servicios externos que la usen perderán acceso inmediatamente.`)) {
      return;
    }
    try {
      await revokeApiKey(k.id);
      loadApiKeys();
    } catch (err: any) {
      alert(err.message || 'Error al revocar llave API');
    }
  };

  const copyToClipboard = (text: string) => {
    navigator.clipboard.writeText(text);
    setCopiedKey(true);
    setTimeout(() => setCopiedKey(false), 2500);
  };

  // ==========================================
  // MANEJO DE CAMBIO DE CONTRASEÑA
  // ==========================================
  const handleChangePasswordSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setPasswordStatus(null);

    if (passwordForm.new_password !== passwordForm.confirm_password) {
      setPasswordStatus({ error: 'La nueva contraseña y su confirmación no coinciden.' });
      return;
    }

    setIsSubmittingPassword(true);
    try {
      const res = await changePassword({
        current_password: passwordForm.current_password,
        new_password: passwordForm.new_password,
      });
      setPasswordStatus({ success: res.message });
      setPasswordForm({ current_password: '', new_password: '', confirm_password: '' });
    } catch (err: any) {
      setPasswordStatus({ error: err.message || 'Error al actualizar contraseña' });
    } finally {
      setIsSubmittingPassword(false);
    }
  };

  const getRoleBadgeVariant = (role: string) => {
    switch (role) {
      case 'superadmin':
        return 'danger';
      case 'admin':
        return 'default';
      case 'rh':
        return 'online';
      case 'supervisor':
        return 'warning';
      case 'auditor':
        return 'secondary';
      default:
        return 'outline';
    }
  };

  return (
    <div className="space-y-6">
      {/* Encabezado Superior */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-xl font-bold tracking-tight text-foreground flex items-center gap-2">
            <ShieldCheck className="h-6 w-6 text-primary" />
            Seguridad & Control de Accesos (RBAC / PBAC)
          </h1>
          <p className="text-xs text-muted-foreground">
            Protección de credenciales con Argon2id, tokens JWT, emisión de Llaves API y permisos granulares por sección.
          </p>
        </div>

        {/* Selector de Pestañas */}
        <div className="flex bg-muted/60 p-1 rounded-xl border border-border/70 self-start sm:self-auto">
          <button
            onClick={() => setActiveTab('users')}
            className={`px-3 py-1.5 text-xs font-medium rounded-lg transition-all flex items-center gap-1.5 ${
              activeTab === 'users' ? 'bg-card text-foreground shadow-sm' : 'text-muted-foreground hover:text-foreground'
            }`}
          >
            <UserCheck className="h-3.5 w-3.5" />
            Usuarios del Sistema
          </button>
          <button
            onClick={() => setActiveTab('keys')}
            className={`px-3 py-1.5 text-xs font-medium rounded-lg transition-all flex items-center gap-1.5 ${
              activeTab === 'keys' ? 'bg-card text-foreground shadow-sm' : 'text-muted-foreground hover:text-foreground'
            }`}
          >
            <KeyRound className="h-3.5 w-3.5" />
            Llaves API (M2M)
          </button>
          <button
            onClick={() => setActiveTab('password')}
            className={`px-3 py-1.5 text-xs font-medium rounded-lg transition-all flex items-center gap-1.5 ${
              activeTab === 'password' ? 'bg-card text-foreground shadow-sm' : 'text-muted-foreground hover:text-foreground'
            }`}
          >
            <Lock className="h-3.5 w-3.5" />
            Mi Cuenta
          </button>
        </div>
      </div>

      {/* PESTAÑA 1: USUARIOS DEL SISTEMA */}
      {activeTab === 'users' && (
        <div className="space-y-4">
          <div className="flex flex-col sm:flex-row items-stretch sm:items-center justify-between gap-3 bg-card p-3 rounded-xl border border-border/70">
            <div className="flex items-center gap-2 flex-1">
              <div className="relative flex-1 max-w-sm">
                <Search className="absolute left-2.5 top-2.5 h-4 w-4 text-muted-foreground" />
                <Input
                  placeholder="Buscar usuario o nombre..."
                  value={searchQuery}
                  onChange={e => setSearchQuery(e.target.value)}
                  onKeyDown={e => e.key === 'Enter' && loadUsers()}
                  className="pl-8 text-xs h-9"
                />
              </div>
              <select
                value={roleFilter}
                onChange={e => setRoleFilter(e.target.value)}
                className="h-9 px-3 rounded-lg border border-border bg-background text-xs text-foreground focus:outline-none focus:ring-1 focus:ring-primary"
              >
                <option value="all">Todos los roles</option>
                <option value="superadmin">Superadmin</option>
                <option value="admin">Administrador</option>
                <option value="rh">Recursos Humanos</option>
                <option value="supervisor">Supervisor</option>
                <option value="auditor">Auditor</option>
                <option value="consulta">Consulta</option>
                <option value="custom">Personalizado</option>
              </select>
              <Button size="sm" variant="outline" onClick={loadUsers} className="h-9 text-xs">
                <RefreshCw className="h-3.5 w-3.5 mr-1" />
                Filtrar
              </Button>
            </div>

            {can('security', 'create') && (
              <Button onClick={handleOpenCreateUser} size="sm" className="h-9 text-xs font-semibold">
                <UserPlus className="h-3.5 w-3.5 mr-1.5" />
                Nuevo Usuario
              </Button>
            )}
          </div>

          <div className="rounded-xl border border-border/80 bg-card overflow-hidden shadow-sm">
            <Table>
              <TableHeader className="bg-muted/30">
                <TableRow>
                  <TableHead className="text-xs font-semibold">Usuario / Correo</TableHead>
                  <TableHead className="text-xs font-semibold">Nombre Completo</TableHead>
                  <TableHead className="text-xs font-semibold">Rol Asignado</TableHead>
                  <TableHead className="text-xs font-semibold text-center">Datos Sensibles</TableHead>
                  <TableHead className="text-xs font-semibold text-center">Estado</TableHead>
                  <TableHead className="text-xs font-semibold">Último Acceso</TableHead>
                  <TableHead className="text-xs font-semibold text-right">Acciones</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {isLoadingUsers ? (
                  <TableRow>
                    <TableCell colSpan={7} className="text-center py-8 text-xs text-muted-foreground">
                      Cargando directorio de usuarios...
                    </TableCell>
                  </TableRow>
                ) : users.length === 0 ? (
                  <TableRow>
                    <TableCell colSpan={7} className="text-center py-8 text-xs text-muted-foreground">
                      No se encontraron usuarios registrados.
                    </TableCell>
                  </TableRow>
                ) : (
                  users.map(u => (
                    <TableRow key={u.id} className="hover:bg-muted/40 transition-colors">
                      <TableCell className="font-mono text-xs font-medium text-foreground">
                        {u.username}
                        {u.is_superadmin && (
                          <span className="ml-1.5 text-[9px] bg-rose-500/10 text-rose-400 border border-rose-500/20 px-1 py-0.2 rounded font-sans font-bold">
                            ROOT
                          </span>
                        )}
                      </TableCell>
                      <TableCell className="text-xs text-foreground font-medium">{u.full_name}</TableCell>
                      <TableCell>
                        <Badge variant={getRoleBadgeVariant(u.role) as any} className="text-[10px] uppercase font-bold">
                          {u.role}
                        </Badge>
                      </TableCell>
                      <TableCell className="text-center">
                        {u.can_view_sensitive || u.is_superadmin ? (
                          <Badge variant="outline" className="text-[10px] text-emerald-400 border-emerald-500/30 bg-emerald-500/10">
                            Autorizado
                          </Badge>
                        ) : (
                          <Badge variant="outline" className="text-[10px] text-muted-foreground border-border bg-muted/40">
                            Enmascarado
                          </Badge>
                        )}
                      </TableCell>
                      <TableCell className="text-center">
                        {u.is_active ? (
                          <span className="inline-flex items-center gap-1 text-[11px] font-medium text-emerald-400">
                            <span className="h-1.5 w-1.5 rounded-full bg-emerald-400" />
                            Activo
                          </span>
                        ) : (
                          <span className="inline-flex items-center gap-1 text-[11px] font-medium text-rose-400">
                            <span className="h-1.5 w-1.5 rounded-full bg-rose-400" />
                            Suspendido
                          </span>
                        )}
                      </TableCell>
                      <TableCell className="text-xs text-muted-foreground font-mono">
                        {u.last_login_at ? u.last_login_at.replace('T', ' ').substring(0, 16) : 'Sin accesos'}
                        <div className="font-sans text-[10px] mt-0.5">
                          {u.mfa_activo
                            ? <span className="text-emerald-400">Doble verificación ✓</span>
                            : <span className="text-amber-400">Sin doble verificación</span>}
                          {u.bloqueado_hasta && new Date(u.bloqueado_hasta) > new Date() && <span className="text-rose-400"> · Bloqueado</span>}
                        </div>
                      </TableCell>
                      <TableCell className="text-right space-x-1">
                        {can('security', 'update') && (
                          <Button
                            variant="ghost"
                            size="sm"
                            onClick={() => handleOpenEditUser(u)}
                            className="h-7 w-7 p-0 text-muted-foreground hover:text-foreground"
                            title="Editar usuario y permisos"
                          >
                            <Edit className="h-3.5 w-3.5" />
                          </Button>
                        )}
                        {can('security', 'update') && u.id !== currentUser?.id && (u.mfa_activo || (u.bloqueado_hasta && new Date(u.bloqueado_hasta) > new Date())) && (!u.is_superadmin || isSuperAdmin()) && (
                          <Button
                            variant="ghost"
                            size="sm"
                            onClick={() => handleResetMfa(u)}
                            className="h-7 px-2 text-[10px] text-amber-400 hover:text-amber-300"
                            title="Restablecer doble verificación y desbloquear"
                          >
                            Restablecer 2FA
                          </Button>
                        )}
                        {can('security', 'delete') && u.id !== currentUser?.id && (!u.is_superadmin || isSuperAdmin()) && (
                          <Button
                            variant="ghost"
                            size="sm"
                            onClick={() => handleDeleteUser(u)}
                            className="h-7 w-7 p-0 text-rose-400 hover:text-rose-300 hover:bg-rose-500/10"
                            title="Eliminar usuario"
                          >
                            <Trash2 className="h-3.5 w-3.5" />
                          </Button>
                        )}
                      </TableCell>
                    </TableRow>
                  ))
                )}
              </TableBody>
            </Table>
          </div>
        </div>
      )}

      {/* PESTAÑA 2: LLAVES API (M2M) */}
      {activeTab === 'keys' && (
        <div className="space-y-4">
          <Card className="border-border/70 bg-gradient-to-r from-card to-muted/20">
            <CardHeader className="pb-3">
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                <div>
                  <CardTitle className="text-sm font-semibold flex items-center gap-2">
                    <KeyRound className="h-4 w-4 text-primary" />
                    Llaves API Criptográficas para Servicios y Automatizaciones
                  </CardTitle>
                  <CardDescription className="text-xs text-muted-foreground">
                    Autentica llamadas REST externas (ej. ERP, nómina o scripts) usando el encabezado <code className="bg-muted px-1.5 py-0.5 rounded text-[11px] font-mono text-primary">X-API-Key: ak_live_...</code> sin necesidad de sesión interactiva.
                  </CardDescription>
                </div>
                {can('security', 'create') && (
                  <Button onClick={handleOpenCreateKey} size="sm" className="h-9 text-xs font-semibold self-start sm:self-auto">
                    <Sparkles className="h-3.5 w-3.5 mr-1.5" />
                    Generar Llave API
                  </Button>
                )}
              </div>
            </CardHeader>
          </Card>

          <div className="rounded-xl border border-border/80 bg-card overflow-hidden shadow-sm">
            <Table>
              <TableHeader className="bg-muted/30">
                <TableRow>
                  <TableHead className="text-xs font-semibold">Identificador / Nombre</TableHead>
                  <TableHead className="text-xs font-semibold">Prefijo de Seguridad</TableHead>
                  <TableHead className="text-xs font-semibold">Alcance (Scopes Autorizados)</TableHead>
                  <TableHead className="text-xs font-semibold text-center">Estado</TableHead>
                  <TableHead className="text-xs font-semibold">Expiración</TableHead>
                  <TableHead className="text-xs font-semibold">Último Uso</TableHead>
                  <TableHead className="text-xs font-semibold text-right">Revocación</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {isLoadingKeys ? (
                  <TableRow>
                    <TableCell colSpan={7} className="text-center py-8 text-xs text-muted-foreground">
                      Cargando llaves API...
                    </TableCell>
                  </TableRow>
                ) : apiKeys.length === 0 ? (
                  <TableRow>
                    <TableCell colSpan={7} className="text-center py-8 text-xs text-muted-foreground">
                      No hay Llaves API emitidas actualmente.
                    </TableCell>
                  </TableRow>
                ) : (
                  apiKeys.map(k => (
                    <TableRow key={k.id} className="hover:bg-muted/40 transition-colors">
                      <TableCell className="font-semibold text-xs text-foreground">{k.name}</TableCell>
                      <TableCell>
                        <code className="bg-muted px-2 py-0.5 rounded text-[11px] font-mono text-primary border border-border">
                          {k.key_prefix}••••••••••••
                        </code>
                      </TableCell>
                      <TableCell>
                        {k.scopes && k.scopes.length > 0 ? (
                          <div className="flex flex-wrap gap-1">
                            {k.scopes.map(s => (
                              <Badge key={s} variant="outline" className="text-[9px] font-mono">
                                {s}
                              </Badge>
                            ))}
                          </div>
                        ) : (
                          <Badge variant="outline" className="text-[9px] text-amber-400 border-amber-500/20 bg-amber-500/10">
                            Acceso Total (Mismo que el usuario)
                          </Badge>
                        )}
                      </TableCell>
                      <TableCell className="text-center">
                        {k.is_active ? (
                          <Badge variant="online" className="text-[10px]">
                            Activa
                          </Badge>
                        ) : (
                          <Badge variant="destructive" className="text-[10px]">
                            Revocada
                          </Badge>
                        )}
                      </TableCell>
                      <TableCell className="text-xs text-muted-foreground font-mono">
                        {k.expires_at ? k.expires_at.replace('T', ' ').substring(0, 10) : 'Sin expiración'}
                      </TableCell>
                      <TableCell className="text-xs text-muted-foreground font-mono">
                        {k.last_used_at ? k.last_used_at.replace('T', ' ').substring(0, 16) : 'Nunca'}
                      </TableCell>
                      <TableCell className="text-right">
                        {can('security', 'delete') && (
                          <Button
                            variant="ghost"
                            size="sm"
                            onClick={() => handleRevokeKey(k)}
                            className="h-7 px-2 text-rose-400 hover:text-rose-300 hover:bg-rose-500/10 text-xs"
                          >
                            Revocar
                          </Button>
                        )}
                      </TableCell>
                    </TableRow>
                  ))
                )}
              </TableBody>
            </Table>
          </div>
        </div>
      )}

      {/* PESTAÑA 3: CAMBIO DE CONTRASEÑA CON ARGON2 */}
      {activeTab === 'password' && (
        <div className="max-w-xl mx-auto space-y-4">
          <MfaAccountCard />
          <Card className="border-border/80 bg-card/80 backdrop-blur-xl shadow-md">
            <CardHeader className="pb-3 border-b border-border/50">
              <CardTitle className="text-base font-semibold flex items-center gap-2">
                <Lock className="h-4 w-4 text-primary" />
                Actualización de Contraseña Segura (Argon2id)
              </CardTitle>
              <CardDescription className="text-xs text-muted-foreground">
                Las contraseñas se almacenan mediante la función criptográfica <strong>Argon2id</strong> con 64MB de coste de memoria, resistente a GPU y ataques de diccionario.
              </CardDescription>
            </CardHeader>
            <CardContent className="pt-4">
              {passwordStatus?.error && (
                <div className="mb-4 rounded-lg bg-rose-500/10 p-3 text-xs text-rose-400 border border-rose-500/20 flex items-center gap-2">
                  <AlertTriangle className="h-4 w-4 shrink-0" />
                  <span>{passwordStatus.error}</span>
                </div>
              )}
              {passwordStatus?.success && (
                <div className="mb-4 rounded-lg bg-emerald-500/10 p-3 text-xs text-emerald-400 border border-emerald-500/20 flex items-center gap-2">
                  <CheckCircle2 className="h-4 w-4 shrink-0" />
                  <span>{passwordStatus.success}</span>
                </div>
              )}

              <form onSubmit={handleChangePasswordSubmit} className="space-y-4">
                <div>
                  <label className="text-xs font-semibold text-muted-foreground uppercase tracking-wider mb-1 block">
                    Contraseña Actual
                  </label>
                  <Input
                    type="password"
                    placeholder="••••••••"
                    value={passwordForm.current_password}
                    onChange={e => setPasswordForm(prev => ({ ...prev, current_password: e.target.value }))}
                    required
                    className="text-xs h-9"
                  />
                </div>

                <div>
                  <label className="text-xs font-semibold text-muted-foreground uppercase tracking-wider mb-1 block">
                    Nueva Contraseña
                  </label>
                  <Input
                    type="password"
                    placeholder="Mínimo 8 caracteres, mayúsculas, minúsculas y números"
                    value={passwordForm.new_password}
                    onChange={e => setPasswordForm(prev => ({ ...prev, new_password: e.target.value }))}
                    required
                    className="text-xs h-9"
                  />
                </div>

                <div>
                  <label className="text-xs font-semibold text-muted-foreground uppercase tracking-wider mb-1 block">
                    Confirmar Nueva Contraseña
                  </label>
                  <Input
                    type="password"
                    placeholder="Repita la nueva contraseña"
                    value={passwordForm.confirm_password}
                    onChange={e => setPasswordForm(prev => ({ ...prev, confirm_password: e.target.value }))}
                    required
                    className="text-xs h-9"
                  />
                </div>

                {/* Checklist de requisitos de fortaleza */}
                <div className="bg-muted/40 p-3 rounded-lg border border-border/60 space-y-1.5 text-[11px]">
                  <div className="font-semibold text-muted-foreground text-[10px] uppercase">Requisitos de ciberseguridad:</div>
                  <div className={`flex items-center gap-1.5 ${passwordForm.new_password.length >= 8 ? 'text-emerald-400' : 'text-muted-foreground'}`}>
                    <Check className="h-3 w-3" /> Mínimo 8 caracteres
                  </div>
                  <div className={`flex items-center gap-1.5 ${/[A-Z]/.test(passwordForm.new_password) ? 'text-emerald-400' : 'text-muted-foreground'}`}>
                    <Check className="h-3 w-3" /> Al menos una letra mayúscula (A-Z)
                  </div>
                  <div className={`flex items-center gap-1.5 ${/[a-z]/.test(passwordForm.new_password) ? 'text-emerald-400' : 'text-muted-foreground'}`}>
                    <Check className="h-3 w-3" /> Al menos una letra minúscula (a-z)
                  </div>
                  <div className={`flex items-center gap-1.5 ${/[0-9]/.test(passwordForm.new_password) ? 'text-emerald-400' : 'text-muted-foreground'}`}>
                    <Check className="h-3 w-3" /> Al menos un número (0-9)
                  </div>
                </div>

                <Button type="submit" disabled={isSubmittingPassword} className="w-full text-xs font-semibold h-9">
                  {isSubmittingPassword ? 'Cifrando con Argon2id...' : 'Actualizar Contraseña'}
                </Button>
              </form>
            </CardContent>
          </Card>
        </div>
      )}

      {/* MODAL: CREAR / EDITAR USUARIO CON MATRIZ DE PERMISOS */}
      {isUserModalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-sm p-4 overflow-y-auto">
          <div className="bg-card border border-border rounded-2xl w-full max-w-3xl max-h-[90vh] flex flex-col shadow-2xl overflow-hidden animate-fade-in my-8">
            <div className="px-6 py-4 border-b border-border flex items-center justify-between">
              <div>
                <h2 className="text-base font-bold text-foreground flex items-center gap-2">
                  <UserPlus className="h-5 w-5 text-primary" />
                  {editingUser ? `Editar Usuario: ${editingUser.username}` : 'Registrar Nuevo Usuario del Sistema'}
                </h2>
                <p className="text-xs text-muted-foreground">
                  Configura las credenciales Argon2, el rol operativo y la matriz granular de acciones autorizadas.
                </p>
              </div>
              <Button variant="ghost" size="sm" onClick={() => setIsUserModalOpen(false)} className="h-8 w-8 p-0">
                ✕
              </Button>
            </div>

            <form onSubmit={handleSaveUser} className="flex-1 overflow-y-auto p-6 space-y-5">
              {userModalError && (
                <div className="rounded-lg bg-rose-500/10 p-3 text-xs text-rose-400 border border-rose-500/20">
                  {userModalError}
                </div>
              )}

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                <div>
                  <label className="text-xs font-semibold text-muted-foreground uppercase tracking-wider mb-1 block">
                    Correo o Identificador
                  </label>
                  <Input
                    type="email"
                    placeholder="usuario@empresa.com"
                    value={userForm.username}
                    onChange={e => setUserForm(prev => ({ ...prev, username: e.target.value }))}
                    disabled={!!editingUser}
                    required
                    className="text-xs h-9"
                  />
                </div>

                <div>
                  <label className="text-xs font-semibold text-muted-foreground uppercase tracking-wider mb-1 block">
                    Nombre Completo
                  </label>
                  <Input
                    placeholder="Juan Carlos Pérez"
                    value={userForm.full_name}
                    onChange={e => setUserForm(prev => ({ ...prev, full_name: e.target.value }))}
                    required
                    className="text-xs h-9"
                  />
                </div>

                <div>
                  <label className="text-xs font-semibold text-muted-foreground uppercase tracking-wider mb-1 block">
                    {editingUser ? 'Nueva Contraseña (Opcional)' : 'Contraseña Inicial (Argon2)'}
                  </label>
                  <Input
                    type="password"
                    placeholder={editingUser ? 'Dejar vacío para conservar actual' : 'Mínimo 8 caracteres'}
                    value={userForm.password}
                    onChange={e => setUserForm(prev => ({ ...prev, password: e.target.value }))}
                    required={!editingUser}
                    className="text-xs h-9"
                  />
                </div>

                <div>
                  <label className="text-xs font-semibold text-muted-foreground uppercase tracking-wider mb-1 block">
                    Rol Predeterminado
                  </label>
                  <select
                    value={userForm.role}
                    onChange={e => handleRoleChangeInModal(e.target.value as AppRole)}
                    className="w-full h-9 px-3 rounded-lg border border-border bg-background text-xs text-foreground focus:outline-none focus:ring-1 focus:ring-primary"
                  >
                    {isSuperAdmin() && <option value="superadmin">Superadmin (Acceso total absoluto)</option>}
                    <option value="admin">Administrador (Gestión operativa)</option>
                    <option value="rh">Recursos Humanos (Personal y Nómina)</option>
                    <option value="supervisor">Supervisor (Turnos y Checadas)</option>
                    <option value="auditor">Auditor (Solo lectura y reportes)</option>
                    <option value="consulta">Consulta (Solo lectura básica)</option>
                    <option value="custom">Personalizado (Matriz manual)</option>
                  </select>
                </div>
              </div>

              {/* Opciones especiales */}
              <div className="flex flex-wrap gap-4 pt-2 border-t border-border/60">
                <label className="flex items-center gap-2 cursor-pointer text-xs">
                  <input
                    type="checkbox"
                    checked={userForm.can_view_sensitive}
                    onChange={e => setUserForm(prev => ({ ...prev, can_view_sensitive: e.target.checked }))}
                    className="rounded border-border text-primary focus:ring-primary"
                  />
                  <span className="font-medium text-foreground">Autorizar visualización de datos salariales y fiscales (RFC, CURP, NSS, Salario Diario)</span>
                </label>

                <label className="flex items-center gap-2 cursor-pointer text-xs">
                  <input
                    type="checkbox"
                    checked={userForm.is_active}
                    onChange={e => setUserForm(prev => ({ ...prev, is_active: e.target.checked }))}
                    className="rounded border-border text-primary focus:ring-primary"
                  />
                  <span className="font-medium text-foreground">Cuenta activa (permite inicio de sesión)</span>
                </label>
              </div>

              {/* Matriz interactiva de permisos */}
              <div className="space-y-3 pt-2 border-t border-border/60">
                <div className="flex items-center justify-between">
                  <div className="text-xs font-bold uppercase tracking-wider text-muted-foreground">
                    Matriz Granular de Permisos por Sección y Acción (PBAC)
                  </div>
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    onClick={() => handleRoleChangeInModal(userForm.role)}
                    className="text-[10px] h-7 px-2"
                  >
                    Restablecer valores del rol
                  </Button>
                </div>

                <div className="border border-border/70 rounded-xl overflow-hidden">
                  <table className="w-full text-xs">
                    <thead className="bg-muted/50 border-b border-border">
                      <tr>
                        <th className="text-left px-3 py-2 font-semibold text-muted-foreground">Sección / Módulo</th>
                        <th className="text-center px-2 py-2 font-semibold text-muted-foreground">Leer</th>
                        <th className="text-center px-2 py-2 font-semibold text-muted-foreground">Crear</th>
                        <th className="text-center px-2 py-2 font-semibold text-muted-foreground">Editar</th>
                        <th className="text-center px-2 py-2 font-semibold text-muted-foreground">Borrar</th>
                        <th className="text-center px-2 py-2 font-semibold text-muted-foreground">Exportar</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-border/50">
                      {(catalog?.sections || [
                        'dashboard',
                        'live',
                        'devices',
                        'employees',
                        'schedules',
                        'attendance',
                        'incidents',
                        'vacations',
                        'payroll',
                        'reports',
                        'security',
                      ]).map(sec => {
                        const acts = userForm.permissions[sec] || [];
                        const desc = catalog?.section_descriptions[sec] || sec;

                        return (
                          <tr key={sec} className="hover:bg-muted/20">
                            <td className="px-3 py-2 font-medium">
                              <span className="text-foreground capitalize">{sec}</span>
                              <span className="block text-[10px] text-muted-foreground font-normal">{desc}</span>
                            </td>
                            {['read', 'create', 'update', 'delete', 'export'].map(action => (
                              <td key={action} className="text-center px-2 py-2">
                                <input
                                  type="checkbox"
                                  checked={acts.includes(action)}
                                  onChange={() => togglePermission(sec, action)}
                                  disabled={userForm.role === 'superadmin'}
                                  className="rounded border-border text-primary focus:ring-primary h-4 w-4"
                                />
                              </td>
                            ))}
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              </div>

              <div className="flex justify-end gap-2 pt-4 border-t border-border">
                <Button type="button" variant="outline" size="sm" onClick={() => setIsUserModalOpen(false)}>
                  Cancelar
                </Button>
                <Button type="submit" size="sm" disabled={isSubmittingUser} className="font-semibold text-xs">
                  {isSubmittingUser ? 'Guardando...' : editingUser ? 'Actualizar Usuario' : 'Crear Usuario'}
                </Button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* MODAL: GENERAR LLAVE API */}
      {isKeyModalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-sm p-4 overflow-y-auto">
          <div className="bg-card border border-border rounded-2xl w-full max-w-md shadow-2xl p-6 space-y-4 animate-fade-in">
            <div>
              <h2 className="text-base font-bold text-foreground flex items-center gap-2">
                <Sparkles className="h-5 w-5 text-primary" />
                Nueva Llave API de Integración
              </h2>
              <p className="text-xs text-muted-foreground">
                Asigne una etiqueta descriptiva y acote los permisos necesarios para la integración.
              </p>
            </div>

            {keyModalError && (
              <div className="rounded-lg bg-rose-500/10 p-3 text-xs text-rose-400 border border-rose-500/20">
                {keyModalError}
              </div>
            )}

            <form onSubmit={handleSaveKey} className="space-y-4">
              <div>
                <label className="text-xs font-semibold text-muted-foreground uppercase tracking-wider mb-1 block">
                  Nombre o Etiqueta de la Llave
                </label>
                <Input
                  placeholder="ej. Receptor de nómina Frappe"
                  value={keyForm.name}
                  onChange={e => setKeyForm(prev => ({ ...prev, name: e.target.value }))}
                  required
                  className="text-xs h-9"
                />
              </div>

              <div>
                <label className="text-xs font-semibold text-muted-foreground uppercase tracking-wider mb-1 block">
                  Vigencia en Días
                </label>
                <select
                  value={keyForm.expires_in_days}
                  onChange={e => setKeyForm(prev => ({ ...prev, expires_in_days: Number(e.target.value) }))}
                  className="w-full h-9 px-3 rounded-lg border border-border bg-background text-xs text-foreground focus:outline-none focus:ring-1 focus:ring-primary"
                >
                  <option value={30}>30 días</option>
                  <option value={90}>90 días (Recomendado)</option>
                  <option value={180}>180 días</option>
                  <option value={365}>1 año</option>
                  <option value={0}>Sin expiración (No recomendado)</option>
                </select>
              </div>

              <div>
                <label className="text-xs font-semibold text-muted-foreground uppercase tracking-wider mb-1 block">
                  Scopes o Permisos Asignados
                </label>
                <div className="grid grid-cols-2 gap-2 text-xs bg-muted/40 p-3 rounded-xl border border-border">
                  {[
                    { id: 'attendance:read', label: 'Leer Asistencias' },
                    { id: 'attendance:create', label: 'Registrar Checadas' },
                    { id: 'reports:export', label: 'Exportar Reportes' },
                    { id: 'payroll:read', label: 'Leer Periodos Nómina' },
                    { id: 'payroll:export', label: 'Descargar Layouts Nómina' },
                    { id: 'employees:read', label: 'Leer Directorio Empleados' },
                    { id: 'devices:read', label: 'Consultar Estado Relojes' },
                  ].map(sc => (
                    <label key={sc.id} className="flex items-center gap-1.5 cursor-pointer">
                      <input
                        type="checkbox"
                        checked={keyForm.scopes.includes(sc.id)}
                        onChange={e => {
                          if (e.target.checked) {
                            setKeyForm(prev => ({ ...prev, scopes: [...prev.scopes, sc.id] }));
                          } else {
                            setKeyForm(prev => ({ ...prev, scopes: prev.scopes.filter(s => s !== sc.id) }));
                          }
                        }}
                        className="rounded border-border text-primary focus:ring-primary"
                      />
                      <span className="text-[11px] text-foreground">{sc.label}</span>
                    </label>
                  ))}
                </div>
              </div>

              <div className="flex justify-end gap-2 pt-2">
                <Button type="button" variant="outline" size="sm" onClick={() => setIsKeyModalOpen(false)}>
                  Cancelar
                </Button>
                <Button type="submit" size="sm" disabled={isSubmittingKey} className="font-semibold text-xs">
                  {isSubmittingKey ? 'Generando...' : 'Generar Llave'}
                </Button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* MODAL DE ENTREGA ÚNICA DE LLAVE API */}
      {createdKeyData && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 backdrop-blur-md p-4">
          <div className="bg-card border border-primary/50 rounded-2xl w-full max-w-lg p-6 space-y-4 shadow-2xl animate-fade-in">
            <div className="flex items-center gap-3">
              <div className="h-10 w-10 rounded-xl bg-emerald-500/20 text-emerald-400 flex items-center justify-center">
                <Check className="h-5 w-5" />
              </div>
              <div>
                <h3 className="text-base font-bold text-foreground">Llave API Generada con Éxito</h3>
                <p className="text-xs text-muted-foreground">Etiqueta: {createdKeyData.name}</p>
              </div>
            </div>

            <div className="rounded-xl bg-amber-500/10 border border-amber-500/30 p-3 text-xs text-amber-300 flex items-start gap-2">
              <AlertTriangle className="h-4 w-4 shrink-0 mt-0.5" />
              <span>
                <strong>Atención:</strong> Por motivos de seguridad criptográfica, esta llave completa <strong>no se volverá a mostrar nunca más</strong>. Cópiela y resguárdela inmediatamente.
              </span>
            </div>

            <div>
              <label className="text-[11px] font-semibold text-muted-foreground uppercase tracking-wider mb-1 block">
                Llave Secreta Completa
              </label>
              <div className="flex items-center gap-2">
                <Input
                  readOnly
                  value={createdKeyData.plain_key}
                  className="font-mono text-xs bg-muted/60 text-emerald-400 select-all"
                />
                <Button
                  onClick={() => copyToClipboard(createdKeyData.plain_key)}
                  size="sm"
                  variant="outline"
                  className="shrink-0 h-9"
                >
                  {copiedKey ? (
                    <>
                      <Check className="h-3.5 w-3.5 text-emerald-400 mr-1" />
                      Copiado
                    </>
                  ) : (
                    <>
                      <Copy className="h-3.5 w-3.5 mr-1" />
                      Copiar
                    </>
                  )}
                </Button>
              </div>
            </div>

            <div className="text-[11px] text-muted-foreground space-y-1 bg-muted/30 p-3 rounded-lg border border-border/50">
              <div className="font-semibold text-foreground">Cómo utilizar esta llave en HTTP:</div>
              <code className="block font-mono text-[10px] text-primary">
                curl -H "X-API-Key: {createdKeyData.plain_key}" http://servidor:8080/api/v1/attendances
              </code>
            </div>

            <div className="flex justify-end pt-2">
              <Button onClick={() => setCreatedKeyData(null)} size="sm" className="font-semibold text-xs">
                He guardado la llave con seguridad
              </Button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
