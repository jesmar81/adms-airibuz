import React, { useEffect, useState } from 'react';
import { ShieldCheck, Smartphone } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { getMfaEstado, regenerarRecuperacion, type MfaEstado } from '@/api/mfa';
import { MfaSetup } from './MfaSetup';

/** Mi cuenta → doble verificación: estado, cambiar de celular y nuevos códigos de recuperación. */
export const MfaAccountCard: React.FC = () => {
  const [estado, setEstado] = useState<MfaEstado | null>(null);
  const [modo, setModo] = useState<'ver' | 'configurar' | 'codigos'>('ver');
  const [codigo, setCodigo] = useState('');
  const [nuevos, setNuevos] = useState<string[]>([]);
  const [error, setError] = useState('');
  const load = () => getMfaEstado().then(setEstado).catch(() => {});
  useEffect(() => { load(); }, []);

  return (
    <div className="rounded-xl border border-border/80 bg-card p-4 space-y-3 text-sm">
      <div className="flex items-center gap-2 font-semibold"><Smartphone className="h-4 w-4 text-primary" /> Doble verificación (Google Authenticator)</div>
      {estado && modo === 'ver' && (
        <>
          <div className="text-xs">
            {estado.activo
              ? <span className="text-emerald-400 flex items-center gap-1"><ShieldCheck className="h-3.5 w-3.5" /> Activa desde {estado.activado_at?.slice(0, 10)} · {estado.codigos_recuperacion_restantes} códigos de recuperación sin usar</span>
              : <span className="text-amber-400">No activa{estado.requerido ? ' (obligatoria para administradores)' : ''}</span>}
          </div>
          <div className="flex flex-wrap gap-2">
            <Button size="sm" variant={estado.activo ? 'outline' : 'default'} onClick={() => setModo('configurar')}>
              {estado.activo ? 'Cambiar de celular' : 'Activar'}
            </Button>
            {estado.activo && <Button size="sm" variant="outline" onClick={() => { setModo('codigos'); setNuevos([]); setCodigo(''); setError(''); }}>Nuevos códigos de recuperación</Button>}
          </div>
        </>
      )}
      {modo === 'configurar' && (
        <>
          <MfaSetup cambio={!!estado?.activo} onDone={() => { setModo('ver'); load(); }} />
          <button className="text-[11px] text-muted-foreground hover:underline" onClick={() => setModo('ver')}>Cancelar</button>
        </>
      )}
      {modo === 'codigos' && (
        <div className="space-y-2">
          {nuevos.length === 0 ? (
            <form className="flex gap-2" onSubmit={e => { e.preventDefault(); setError('');
              regenerarRecuperacion(codigo).then(r => { setNuevos(r.codigos_recuperacion); load(); })
                .catch((e: any) => setError(e?.data?.detail || e.message)); }}>
              <Input inputMode="numeric" maxLength={6} placeholder="Código de la app" value={codigo} onChange={e => setCodigo(e.target.value.replace(/\D/g, ''))} />
              <Button size="sm" type="submit" disabled={codigo.length !== 6}>Generar</Button>
            </form>
          ) : (
            <>
              <p className="text-xs text-muted-foreground">Los anteriores ya no sirven. Guarda estos; no se volverán a mostrar.</p>
              <div className="grid grid-cols-2 gap-1.5 rounded-lg border border-border bg-muted/30 p-3 font-mono text-xs select-all">
                {nuevos.map(c => <div key={c}>{c}</div>)}
              </div>
            </>
          )}
          {error && <div className="text-xs text-rose-400">{error}</div>}
          <button className="text-[11px] text-muted-foreground hover:underline" onClick={() => setModo('ver')}>Listo</button>
        </div>
      )}
    </div>
  );
};
