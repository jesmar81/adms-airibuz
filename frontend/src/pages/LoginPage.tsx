import React, { useState } from 'react';
import { Fingerprint, Lock, Mail, ShieldCheck, ArrowRight, Loader2, Smartphone } from 'lucide-react';
import { Card, CardHeader, CardTitle, CardDescription, CardContent, CardFooter } from '@/components/ui/card';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { useAuth } from '@/hooks/useAuth';

export const LoginPage: React.FC = () => {
  const { login } = useAuth();
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState('');
  const [pideCodigo, setPideCodigo] = useState(false);
  const [codigo, setCodigo] = useState('');

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    setIsLoading(true);

    try {
      const res = await login(username, password, pideCodigo ? codigo : undefined);
      if (res.mfa) {
        setPideCodigo(true);
      } else if (!res.success) {
        setError(res.error || 'Credenciales inválidas o servidor no disponible.');
        if (pideCodigo) setCodigo('');
      }
    } catch (err: any) {
      setError(err?.message || 'Error al iniciar sesión.');
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <div className="flex min-h-screen w-screen items-center justify-center bg-background px-4 relative overflow-hidden">
      {/* Background ambient lighting effects */}
      <div className="absolute top-1/4 left-1/2 -translate-x-1/2 -translate-y-1/2 w-[500px] h-[500px] bg-primary/10 rounded-full blur-3xl pointer-events-none" />
      <div className="absolute bottom-10 right-10 w-[300px] h-[300px] bg-blue-600/10 rounded-full blur-3xl pointer-events-none" />

      <div className="w-full max-w-md relative z-10 space-y-6">
        {/* Brand Header */}
        <div className="flex flex-col items-center text-center space-y-2">
          <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-gradient-to-tr from-primary to-blue-600 text-white shadow-lg shadow-primary/25 mb-1">
            <Fingerprint className="h-7 w-7" />
          </div>
          <h1 className="text-xl font-bold tracking-tight text-foreground">
            ADMS AIRIBUZ
          </h1>
          <p className="text-xs text-muted-foreground font-mono">
            ZKTeco SilkFP-100TA Enterprise Attendance Platform
          </p>
        </div>

        {/* Card */}
        <Card className="border-border/80 bg-card/80 backdrop-blur-xl shadow-2xl">
          <CardHeader className="space-y-1 pb-4">
            <CardTitle className="text-base font-semibold text-foreground text-center">
              Iniciar Sesión Administrativa
            </CardTitle>
            <CardDescription className="text-xs text-center text-muted-foreground">
              Accede al monitor de transacciones en tiempo real y gestión biométrica
            </CardDescription>
          </CardHeader>

          <CardContent className="space-y-4">
            {error && (
              <div className="rounded-lg bg-rose-500/10 p-2.5 text-xs text-rose-400 border border-rose-500/20">
                {error}
              </div>
            )}

            <form onSubmit={handleSubmit} className="space-y-3.5">
              {!pideCodigo && (<>
              <div>
                <label className="text-xs font-semibold text-muted-foreground uppercase tracking-wider mb-1 block">
                  Usuario o Correo
                </label>
                <Input
                  type="email"
                  placeholder="admin@empresa.com"
                  icon={<Mail className="h-4 w-4" />}
                  value={username}
                  onChange={e => setUsername(e.target.value)}
                  required
                />
              </div>

              <div>
                <label className="text-xs font-semibold text-muted-foreground uppercase tracking-wider mb-1 block">
                  Contraseña
                </label>
                <Input
                  type="password"
                  placeholder="••••••••"
                  icon={<Lock className="h-4 w-4" />}
                  value={password}
                  onChange={e => setPassword(e.target.value)}
                  required
                />
              </div>
              </>)}

              {pideCodigo && (
                <div className="space-y-2">
                  <label className="text-xs font-semibold text-muted-foreground uppercase tracking-wider mb-1 block">
                    Código de verificación
                  </label>
                  <Input
                    autoFocus
                    inputMode="text"
                    autoComplete="one-time-code"
                    placeholder="123456"
                    icon={<Smartphone className="h-4 w-4" />}
                    value={codigo}
                    onChange={e => setCodigo(e.target.value)}
                    maxLength={11}
                    required
                  />
                  <p className="text-[11px] text-muted-foreground">
                    Abre Google Authenticator y escribe el código de 6 dígitos de <b>{username}</b>. Si perdiste el celular,
                    usa uno de tus códigos de recuperación.
                  </p>
                  <button type="button" className="text-[11px] text-primary hover:underline"
                    onClick={() => { setPideCodigo(false); setCodigo(''); setError(''); }}>
                    ← Usar otra cuenta
                  </button>
                </div>
              )}

              <Button
                type="submit"
                className="w-full mt-2 font-medium"
                disabled={isLoading}
              >
                {isLoading ? (
                  <>
                    <Loader2 className="mr-2 h-4 w-4 animate-spin" />
                    Autenticando...
                  </>
                ) : (
                  <>
                    {pideCodigo ? 'Verificar' : 'Entrar al Sistema'}
                    <ArrowRight className="ml-2 h-4 w-4" />
                  </>
                )}
              </Button>
            </form>

          </CardContent>

          <CardFooter className="pt-0 flex flex-col items-center space-y-2 border-t border-border/50 p-4">
            <div className="flex items-center space-x-2 text-[11px] text-muted-foreground">
              <ShieldCheck className="h-3.5 w-3.5 text-emerald-400" />
              <span>Criptografía AES-256-GCM & JWT Tokens HS256</span>
            </div>
          </CardFooter>
        </Card>
      </div>
    </div>
  );
};
