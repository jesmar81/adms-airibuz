import React, { useState } from 'react';
import { Copy, Download, KeyRound, Loader2, ShieldCheck, Smartphone } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { useAuth } from '@/context/AuthContext';
import { activarMfa, iniciarMfa, type MfaInicio } from '@/api/mfa';

const err = (e: any) => (typeof e?.data?.detail === 'string' ? e.data.detail : e?.message || 'Error');

/**
 * Configura Google Authenticator: contraseña → QR → primer código → códigos de recuperación.
 * `cambio` = ya tiene doble verificación y la mueve a otro celular (pide además un código actual).
 */
export const MfaSetup: React.FC<{ cambio?: boolean; onDone?: () => void }> = ({ cambio, onDone }) => {
  const { user, setSession } = useAuth();
  const [paso, setPaso] = useState<'clave' | 'qr' | 'codigos'>('clave');
  const [password, setPassword] = useState('');
  const [actual, setActual] = useState('');
  const [codigo, setCodigo] = useState('');
  const [qr, setQr] = useState<MfaInicio | null>(null);
  const [codigos, setCodigos] = useState<string[]>([]);
  const [sesion, setSesionNueva] = useState<{ access_token: string; user: any } | null>(null);
  const [guardados, setGuardados] = useState(false);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  const run = async (fn: () => Promise<void>) => {
    setError(''); setBusy(true);
    try { await fn(); } catch (e) { setError(err(e)); } finally { setBusy(false); }
  };

  const texto = `Códigos de recuperación ADMS – ${user?.username}\nCada código sirve una sola vez.\n\n${codigos.join('\n')}\n`;
  const descargar = () => {
    const a = document.createElement('a');
    a.href = URL.createObjectURL(new Blob([texto], { type: 'text/plain' }));
    a.download = 'codigos_recuperacion_adms.txt';
    a.click();
    URL.revokeObjectURL(a.href);
  };

  return (
    <div className="space-y-4 text-sm">
      {error && <div className="rounded-lg bg-rose-500/10 p-2.5 text-xs text-rose-400 border border-rose-500/20">{error}</div>}

      {paso === 'clave' && (
        <form className="space-y-3" onSubmit={e => { e.preventDefault(); run(async () => { setQr(await iniciarMfa(password, cambio ? actual : undefined)); setPaso('qr'); }); }}>
          <p className="text-xs text-muted-foreground">
            Instala <b>Google Authenticator</b> en tu celular (App Store o Google Play). Para empezar, confirma tu contraseña.
          </p>
          <Input type="password" placeholder="Contraseña" value={password} onChange={e => setPassword(e.target.value)} required autoFocus />
          {cambio && <Input placeholder="Código actual de la app (o de recuperación)" value={actual} onChange={e => setActual(e.target.value)} required />}
          <Button type="submit" disabled={busy} className="w-full">{busy ? <Loader2 className="h-4 w-4 animate-spin" /> : 'Continuar'}</Button>
        </form>
      )}

      {paso === 'qr' && qr && (
        <form className="space-y-3" onSubmit={e => { e.preventDefault(); run(async () => {
          const r = await activarMfa(codigo);
          setCodigos(r.codigos_recuperacion); setSesionNueva(r.sesion); setPaso('codigos');
        }); }}>
          <ol className="text-xs text-muted-foreground list-decimal pl-4 space-y-1">
            <li>En Google Authenticator toca <b>+</b> → <b>Escanear un código QR</b>.</li>
            <li>Escanea este código (aparecerá como <b>{qr.emisor}</b>).</li>
            <li>Escribe abajo el código de 6 dígitos que muestra la app.</li>
          </ol>
          <div className="flex justify-center">
            <div className="rounded-lg bg-white p-2" dangerouslySetInnerHTML={{ __html: qr.qr_svg }} />
          </div>
          <details className="text-[11px] text-muted-foreground">
            <summary className="cursor-pointer">¿No puedes escanear? Escribe la clave a mano</summary>
            <div className="mt-1 flex items-center gap-2">
              <code className="font-mono break-all select-all">{qr.semilla.match(/.{1,4}/g)?.join(' ')}</code>
              <button type="button" onClick={() => navigator.clipboard?.writeText(qr.semilla)}><Copy className="h-3.5 w-3.5" /></button>
            </div>
            <div>Cuenta: {qr.cuenta} · Tipo: basada en tiempo</div>
          </details>
          <Input autoFocus inputMode="numeric" autoComplete="one-time-code" maxLength={6} placeholder="123456"
            icon={<Smartphone className="h-4 w-4" />} value={codigo} onChange={e => setCodigo(e.target.value.replace(/\D/g, ''))} required />
          <Button type="submit" disabled={busy || codigo.length !== 6} className="w-full">{busy ? <Loader2 className="h-4 w-4 animate-spin" /> : 'Activar'}</Button>
        </form>
      )}

      {paso === 'codigos' && (
        <div className="space-y-3">
          <div className="flex items-center gap-2 text-emerald-400 text-xs font-semibold"><ShieldCheck className="h-4 w-4" /> Doble verificación activada</div>
          <p className="text-xs text-muted-foreground">
            Guarda estos <b>códigos de recuperación</b> en un lugar seguro (impresos o en tu gestor de contraseñas). Si pierdes el celular,
            cada uno te deja entrar <b>una sola vez</b>. No se volverán a mostrar.
          </p>
          <div className="grid grid-cols-2 gap-1.5 rounded-lg border border-border bg-muted/30 p-3 font-mono text-xs select-all">
            {codigos.map(c => <div key={c}>{c}</div>)}
          </div>
          <div className="flex gap-2">
            <Button size="sm" variant="outline" onClick={descargar}><Download className="h-3.5 w-3.5 mr-1" /> Descargar</Button>
            <Button size="sm" variant="outline" onClick={() => navigator.clipboard?.writeText(texto)}><Copy className="h-3.5 w-3.5 mr-1" /> Copiar</Button>
          </div>
          <label className="flex items-center gap-2 text-xs"><input type="checkbox" checked={guardados} onChange={e => setGuardados(e.target.checked)} /> Ya guardé mis códigos</label>
          <Button className="w-full" disabled={!guardados} onClick={() => { if (sesion) setSession(sesion.access_token, sesion.user); onDone?.(); }}>
            <KeyRound className="h-4 w-4 mr-1" /> Continuar
          </Button>
        </div>
      )}
    </div>
  );
};

/** Pantalla completa: administrador que todavía no configura la doble verificación. */
export const MfaRequiredPage: React.FC = () => {
  const { user, logout } = useAuth();
  return (
    <div className="flex min-h-screen w-screen items-center justify-center bg-background px-4">
      <div className="w-full max-w-md rounded-xl border border-border/80 bg-card p-6 space-y-4 shadow-2xl">
        <div className="space-y-1 text-center">
          <ShieldCheck className="h-8 w-8 text-primary mx-auto" />
          <h1 className="text-base font-semibold">Activa la doble verificación</h1>
          <p className="text-xs text-muted-foreground">
            Las cuentas de administrador ({user?.username}) deben entrar con contraseña y un código del celular.
            Se configura una sola vez.
          </p>
        </div>
        <MfaSetup />
        <button className="text-[11px] text-muted-foreground hover:underline w-full text-center" onClick={logout}>Cerrar sesión</button>
      </div>
    </div>
  );
};
