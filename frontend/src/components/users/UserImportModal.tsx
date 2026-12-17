import React, { useEffect, useMemo, useRef, useState } from 'react';
import {
  Upload,
  Download,
  FileSpreadsheet,
  CheckCircle2,
  AlertCircle,
  AlertTriangle,
  X,
  Users,
  RefreshCw,
  ClipboardPaste,
} from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import { Table, TableHeader, TableBody, TableHead, TableRow, TableCell } from '@/components/ui/table';
import { downloadUserImportTemplate, importUsers, parseUserImportFile, previewUserImport } from '@/api/users';
import { triggerFileDownload } from '@/api/client';
import type { Device, UserImportRow, UserImportResponse, UserImportPreview } from '@/types';

interface UserImportModalProps {
  open: boolean;
  onClose: () => void;
  onSuccess: () => void;
  devices: Device[];
}

type Mode = 'upsert' | 'create_only';

// Encabezado (clave técnica o título de la plantilla) -> campo. Igual que en el servidor.
const norm = (s: string) =>
  s.normalize('NFKD').replace(/[̀-ͯ]/g, '').toLowerCase().replace(/[^a-z0-9]+/g, '');
const HEADERS: Record<string, keyof UserImportRow> = {};
(
  [
    ['pin', 'PIN'],
    ['numero_trabajador', 'No. trabajador'],
    ['nombres', 'Nombre(s)'],
    ['apellido_paterno', 'Apellido paterno'],
    ['apellido_materno', 'Apellido materno'],
    ['fecha_alta', 'Fecha de alta'],
    ['turno', 'Turno'],
    ['puesto', 'Puesto'],
    ['curp', 'CURP'],
    ['rfc', 'RFC'],
    ['nss_imss', 'NSS (IMSS)'],
    ['fecha_nacimiento', 'Fecha de nacimiento'],
    ['salario_diario', 'Salario diario'],
    ['salario_diario_cotizacion', 'SBC'],
    ['card', 'Tarjeta'],
    ['direccion_calle', 'Calle y número'],
    ['colonia', 'Colonia'],
    ['codigo_postal', 'C.P.'],
    ['municipio_alcaldia', 'Municipio / Alcaldía'],
    ['estado', 'Estado'],
  ] as [keyof UserImportRow, string][]
).forEach(([k, t]) => {
  HEADERS[norm(k)] = k;
  HEADERS[norm(t)] = k;
});
Object.assign(HEADERS, {
  nombre: 'nombre_completo',
  nombrecompleto: 'nombre_completo',
  nss: 'nss_imss',
  cp: 'codigo_postal',
  calle: 'direccion_calle',
  municipio: 'municipio_alcaldia',
});

const parseLine = (line: string, d: string): string[] => {
  const out: string[] = [];
  let cur = '';
  let q = false;
  for (const ch of line) {
    if (ch === '"') q = !q;
    else if (ch === d && !q) {
      out.push(cur.trim());
      cur = '';
    } else cur += ch;
  }
  out.push(cur.trim());
  return out;
};

/** CSV o texto pegado desde Excel. La primera fila debe traer los encabezados de la plantilla. */
function parseText(raw: string): { rows: UserImportRow[]; error?: string } {
  const lines = raw.split(/\r?\n/).filter(l => l.trim().length > 0);
  if (lines.length < 2) return { rows: [], error: 'Incluye la fila de encabezados y al menos un trabajador.' };
  const first = lines[0];
  const d = first.includes('\t') ? '\t' : first.includes(';') && !first.includes(',') ? ';' : ',';
  const cols = parseLine(first.replace(/^﻿/, ''), d).map(h => HEADERS[norm(h.replace('*', ''))]);
  if (!cols.includes('pin')) {
    return { rows: [], error: 'No encontré la columna «PIN» en la primera fila. Copia también los encabezados de la plantilla.' };
  }
  const rows: UserImportRow[] = [];
  lines.slice(1).forEach((line, i) => {
    const parts = parseLine(line, d);
    const row: Record<string, string | number> = { fila: i + 2 };
    let vacia = true;
    cols.forEach((k, idx) => {
      const v = (parts[idx] ?? '').replace(/^["']|["']$/g, '').trim();
      if (k && v) {
        row[k] = v;
        vacia = false;
      }
    });
    if (!vacia) rows.push(row as unknown as UserImportRow);
  });
  return { rows };
}

const ACCION: Record<string, { label: string; cls: string }> = {
  crear: { label: 'ALTA', cls: 'bg-emerald-500/20 text-emerald-400 border-emerald-500/30' },
  creado: { label: 'DADO DE ALTA', cls: 'bg-emerald-500/20 text-emerald-400 border-emerald-500/30' },
  actualizar: { label: 'ACTUALIZAR', cls: 'bg-sky-500/20 text-sky-400 border-sky-500/30' },
  actualizado: { label: 'ACTUALIZADO', cls: 'bg-sky-500/20 text-sky-400 border-sky-500/30' },
  omitir: { label: 'OMITIR', cls: 'bg-muted text-muted-foreground border-border' },
  omitido: { label: 'OMITIDO', cls: 'bg-muted text-muted-foreground border-border' },
  error: { label: 'ERROR', cls: 'bg-rose-500/20 text-rose-400 border-rose-500/30' },
  'sin cambios': { label: 'SIN GUARDAR', cls: 'bg-muted text-muted-foreground border-border' },
};

const Mensajes: React.FC<{ errores?: string[]; avisos?: string[] }> = ({ errores = [], avisos = [] }) => (
  <div className="space-y-0.5">
    {errores.map((e, i) => (
      <p key={`e${i}`} className="text-rose-400 flex gap-1">
        <AlertCircle className="h-3 w-3 mt-0.5 shrink-0" />
        {e}
      </p>
    ))}
    {avisos.map((a, i) => (
      <p key={`a${i}`} className="text-amber-400 flex gap-1">
        <AlertTriangle className="h-3 w-3 mt-0.5 shrink-0" />
        {a}
      </p>
    ))}
    {errores.length === 0 && avisos.length === 0 && <span className="text-muted-foreground">Correcto</span>}
  </div>
);

export const UserImportModal: React.FC<UserImportModalProps> = ({ open, onClose, onSuccess, devices }) => {
  const authorized = useMemo(
    () =>
      devices
        .filter(d => d.authorization_status === 'authorized')
        // Primero el que está en línea y el que se vio más recientemente.
        .sort(
          (a, b) =>
            Number(b.status === 'online') - Number(a.status === 'online') ||
            String(b.last_seen ?? '').localeCompare(String(a.last_seen ?? '')),
        ),
    [devices],
  );
  const [activeTab, setActiveTab] = useState<'file' | 'paste'>('file');
  const [pastedText, setPastedText] = useState('');
  const [rows, setRows] = useState<UserImportRow[]>([]);
  const [preview, setPreview] = useState<UserImportPreview | null>(null);
  const [fileName, setFileName] = useState('');
  const [mode, setMode] = useState<Mode>('upsert');
  const [selectedDeviceId, setSelectedDeviceId] = useState('');
  const [incluirActuales, setIncluirActuales] = useState(true);
  const [soloProblemas, setSoloProblemas] = useState(false);
  const [busy, setBusy] = useState<'' | 'template' | 'reading' | 'saving'>('');
  const [result, setResult] = useState<UserImportResponse | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const fileRef = useRef<File | null>(null);

  useEffect(() => {
    if (!selectedDeviceId && authorized[0]) setSelectedDeviceId(authorized[0].id);
  }, [authorized, selectedDeviceId]);

  if (!open) return null;

  const reset = () => {
    setRows([]);
    setPreview(null);
    setResult(null);
    setPastedText('');
    setFileName('');
    setErrorMessage(null);
    fileRef.current = null;
    if (fileInputRef.current) fileInputRef.current.value = '';
  };

  const revisar = async (r: UserImportRow[], m: Mode) => {
    setBusy('reading');
    setErrorMessage(null);
    try {
      setPreview(await previewUserImport({ users: r, mode: m }));
    } catch (err: any) {
      setErrorMessage(err?.message || 'No se pudo revisar la información.');
      setPreview(null);
    } finally {
      setBusy('');
    }
  };

  const leerArchivo = async (file: File, m: Mode) => {
    setResult(null);
    setErrorMessage(null);
    setFileName(file.name);
    fileRef.current = file;
    if (/\.xlsx$/i.test(file.name)) {
      setBusy('reading');
      try {
        const res = await parseUserImportFile(file, m);
        setRows(res.rows);
        setPreview(res.preview);
      } catch (err: any) {
        setRows([]);
        setPreview(null);
        setErrorMessage(err?.message || 'No se pudo leer el archivo.');
      } finally {
        setBusy('');
      }
      return;
    }
    if (/\.xls$/i.test(file.name)) {
      setErrorMessage('Formato .xls antiguo: en Excel usa «Guardar como» → Libro de Excel (.xlsx).');
      return;
    }
    const text = await file.text();
    const { rows: r, error } = parseText(text);
    setRows(r);
    if (error) {
      setPreview(null);
      setErrorMessage(error);
    } else await revisar(r, m);
  };

  const cambiarModo = async (m: Mode) => {
    setMode(m);
    if (rows.length) await revisar(rows, m);
  };

  const descargarPlantilla = async () => {
    setBusy('template');
    setErrorMessage(null);
    try {
      const blob = await downloadUserImportTemplate(incluirActuales);
      const hoy = new Date().toLocaleDateString('en-CA', { timeZone: 'America/Mexico_City' });
      triggerFileDownload(blob, `plantilla_trabajadores_${hoy}.xlsx`);
    } catch (err: any) {
      setErrorMessage(err?.message || 'Error al descargar la plantilla');
    } finally {
      setBusy('');
    }
  };

  const onPaste = async (val: string) => {
    setPastedText(val);
    setResult(null);
    const { rows: r, error } = parseText(val);
    setRows(r);
    if (error) {
      setPreview(null);
      if (val.trim()) setErrorMessage(error);
      return;
    }
    await revisar(r, mode);
  };

  const guardar = async () => {
    if (!rows.length || !preview || preview.con_errores > 0) return;
    setBusy('saving');
    setErrorMessage(null);
    try {
      const res = await importUsers({ users: rows, default_device_id: selectedDeviceId || undefined, mode });
      setResult(res);
      if (res.errores === 0) onSuccess();
    } catch (err: any) {
      setErrorMessage(err?.message || 'Error al guardar la importación');
    } finally {
      setBusy('');
    }
  };

  const filas = preview?.filas.filter(f => !soloProblemas || f.errores.length || f.avisos.length) ?? [];
  const nuevos = preview?.crear ?? 0;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 backdrop-blur-sm p-4 overflow-y-auto">
      <div className="relative w-full max-w-6xl rounded-2xl border border-border/80 bg-card p-6 shadow-2xl my-8 max-h-[92vh] flex flex-col">
        {/* Encabezado */}
        <div className="flex items-start justify-between pb-4 border-b border-border/70 shrink-0 gap-4">
          <div className="flex items-center gap-3">
            <div className="rounded-xl bg-primary/10 p-2.5 text-primary">
              <Users className="h-5 w-5" />
            </div>
            <div>
              <h2 className="text-base font-bold text-foreground">Importar trabajadores desde Excel</h2>
              <p className="text-xs text-muted-foreground">
                1. Descarga la plantilla · 2. Llénala · 3. Súbela y revisa · 4. Guarda
              </p>
            </div>
          </div>
          <div className="flex items-center gap-3">
            <label className="flex items-center gap-1.5 text-xs text-muted-foreground cursor-pointer">
              <input type="checkbox" checked={incluirActuales} onChange={e => setIncluirActuales(e.target.checked)} />
              Incluir trabajadores actuales
            </label>
            <Button
              size="sm"
              variant="outline"
              onClick={descargarPlantilla}
              disabled={busy !== ''}
              className="h-8 text-xs gap-1.5"
            >
              <Download className="h-3.5 w-3.5 text-primary" />
              {busy === 'template' ? 'Descargando...' : 'Descargar plantilla Excel'}
            </Button>
            <button onClick={onClose} className="rounded-lg p-1.5 text-muted-foreground hover:bg-muted/60 hover:text-foreground">
              <X className="h-4 w-4" />
            </button>
          </div>
        </div>

        <div className="flex-1 overflow-y-auto py-4 space-y-4 text-xs">
          {errorMessage && (
            <div className="rounded-xl border border-rose-500/30 bg-rose-500/10 p-3 text-rose-400 flex items-center gap-2">
              <AlertCircle className="h-4 w-4 shrink-0" />
              <span>{errorMessage}</span>
            </div>
          )}

          {result ? (
            <div className="space-y-4">
              {result.errores > 0 ? (
                <div className="rounded-xl border border-rose-500/30 bg-rose-500/10 p-4 text-rose-400 font-semibold flex items-center gap-2">
                  <AlertCircle className="h-5 w-5" />
                  No se guardó nada: {result.errores} renglón(es) con errores. Corrige el archivo y vuelve a subirlo.
                </div>
              ) : (
                <div className="rounded-xl border border-emerald-500/30 bg-emerald-500/10 p-4">
                  <div className="flex items-center gap-2 text-emerald-400 font-semibold">
                    <CheckCircle2 className="h-5 w-5" />
                    Importación guardada: {result.creados} alta(s), {result.actualizados} actualización(es).
                  </div>
                  {result.creados > 0 && (
                    <p className="mt-1 text-muted-foreground">
                      Los nuevos se envían al reloj en unos segundos. Después hay que enrolar sus huellas.
                    </p>
                  )}
                </div>
              )}
              <div className="rounded-xl border border-border/80 overflow-hidden max-h-[50vh] overflow-y-auto">
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead>Fila</TableHead>
                      <TableHead>PIN</TableHead>
                      <TableHead>Trabajador</TableHead>
                      <TableHead>Resultado</TableHead>
                      <TableHead>Detalle</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {result.detalles.map((d, i) => (
                      <TableRow key={i}>
                        <TableCell className="font-mono text-muted-foreground">{d.fila ?? '—'}</TableCell>
                        <TableCell className="font-mono font-bold">{d.pin}</TableCell>
                        <TableCell>{d.name || '—'}</TableCell>
                        <TableCell>
                          <Badge className={`text-[10px] ${ACCION[d.action]?.cls ?? ''}`}>{ACCION[d.action]?.label ?? d.action}</Badge>
                        </TableCell>
                        <TableCell>
                          {d.errores?.length || d.avisos?.length ? (
                            <Mensajes errores={d.errores} avisos={d.avisos} />
                          ) : (
                            <span className="text-muted-foreground">{d.message}</span>
                          )}
                        </TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </div>
              <div className="flex justify-end gap-2">
                <Button size="sm" variant="outline" onClick={reset} className="h-8 text-xs">
                  Nueva importación
                </Button>
                <Button size="sm" onClick={onClose} className="h-8 text-xs">
                  Cerrar
                </Button>
              </div>
            </div>
          ) : (
            <>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-3 p-3 rounded-xl border border-border/60 bg-muted/20">
                <div className="space-y-1">
                  <label className="font-semibold text-foreground">Si el PIN ya existe:</label>
                  <div className="flex items-center gap-2">
                    {(
                      [
                        ['upsert', 'Actualizar sus datos'],
                        ['create_only', 'Solo dar de alta nuevos'],
                      ] as [Mode, string][]
                    ).map(([m, label]) => (
                      <button
                        key={m}
                        type="button"
                        onClick={() => cambiarModo(m)}
                        className={`px-2.5 py-1 rounded-lg transition-colors ${
                          mode === m ? 'bg-primary text-primary-foreground font-semibold' : 'bg-background text-muted-foreground hover:text-foreground'
                        }`}
                      >
                        {label}
                      </button>
                    ))}
                  </div>
                  <p className="text-[11px] text-muted-foreground">Las celdas vacías no borran datos que ya existen.</p>
                </div>
                {authorized.length > 1 && (
                  <div className="space-y-1">
                    <label className="font-semibold text-foreground">Reloj donde se dan de alta los nuevos:</label>
                    <select
                      value={selectedDeviceId}
                      onChange={e => setSelectedDeviceId(e.target.value)}
                      className="w-full rounded-lg border border-border bg-background px-2.5 py-1"
                    >
                      {authorized.map(d => (
                        <option key={d.id} value={d.id}>
                          {d.alias || d.sn} ({d.sn}){d.status === 'online' ? ' · en línea' : ' · fuera de línea'}
                        </option>
                      ))}
                    </select>
                  </div>
                )}
              </div>

              <div className="flex border-b border-border/70 gap-4">
                {(
                  [
                    ['file', 'Subir archivo', FileSpreadsheet],
                    ['paste', 'Copiar y pegar desde Excel', ClipboardPaste],
                  ] as const
                ).map(([t, label, Icon]) => (
                  <button
                    key={t}
                    type="button"
                    onClick={() => setActiveTab(t)}
                    className={`pb-2 font-semibold flex items-center gap-1.5 border-b-2 -mb-[2px] ${
                      activeTab === t ? 'border-primary text-primary' : 'border-transparent text-muted-foreground hover:text-foreground'
                    }`}
                  >
                    <Icon className="h-4 w-4" />
                    {label}
                  </button>
                ))}
              </div>

              {activeTab === 'file' ? (
                <div
                  onClick={() => fileInputRef.current?.click()}
                  onDragOver={e => e.preventDefault()}
                  onDrop={e => {
                    e.preventDefault();
                    const f = e.dataTransfer.files?.[0];
                    if (f) leerArchivo(f, mode);
                  }}
                  className="rounded-xl border-2 border-dashed border-border/80 p-8 text-center hover:border-primary/60 cursor-pointer bg-muted/10"
                >
                  <input
                    ref={fileInputRef}
                    type="file"
                    accept=".xlsx,.csv,.txt"
                    onChange={e => {
                      const f = e.target.files?.[0];
                      if (f) leerArchivo(f, mode);
                    }}
                    className="hidden"
                  />
                  <Upload className="h-8 w-8 text-primary mx-auto mb-2 opacity-80" />
                  <p className="font-semibold text-foreground">{fileName || 'Haz clic o arrastra aquí la plantilla llena'}</p>
                  <p className="text-muted-foreground text-[11px] mt-1">Excel (.xlsx) de la plantilla. También acepta CSV.</p>
                </div>
              ) : (
                <div className="space-y-1">
                  <textarea
                    rows={6}
                    value={pastedText}
                    onChange={e => onPaste(e.target.value)}
                    placeholder="Selecciona en Excel los renglones INCLUYENDO la fila de encabezados de la plantilla, copia (Ctrl+C) y pega aquí (Ctrl+V)."
                    className="w-full rounded-xl border border-border bg-background p-3 font-mono text-foreground focus:border-primary focus:outline-none"
                  />
                </div>
              )}

              {busy === 'reading' && (
                <p className="flex items-center gap-2 text-muted-foreground">
                  <RefreshCw className="h-3.5 w-3.5 animate-spin" /> Revisando renglones...
                </p>
              )}

              {preview && (
                <div className="space-y-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-semibold text-foreground mr-1">{preview.total} renglones:</span>
                    <Badge className={ACCION.crear.cls}>{preview.crear} altas</Badge>
                    <Badge className={ACCION.actualizar.cls}>{preview.actualizar} actualizaciones</Badge>
                    {preview.omitir > 0 && <Badge className={ACCION.omitir.cls}>{preview.omitir} se omiten</Badge>}
                    <Badge className={ACCION.error.cls}>{preview.con_errores} con errores</Badge>
                    <Badge className="bg-amber-500/20 text-amber-400 border-amber-500/30">{preview.con_avisos} con avisos</Badge>
                    <label className="ml-auto flex items-center gap-1.5 text-muted-foreground cursor-pointer">
                      <input type="checkbox" checked={soloProblemas} onChange={e => setSoloProblemas(e.target.checked)} />
                      Solo renglones con errores o avisos
                    </label>
                  </div>
                  {preview.con_errores > 0 && (
                    <p className="text-rose-400">
                      Corrige los errores en tu Excel y vuelve a subirlo. No se guarda nada mientras haya errores. Los avisos no
                      impiden guardar.
                    </p>
                  )}
                  <div className="rounded-xl border border-border/80 overflow-hidden max-h-[45vh] overflow-y-auto">
                    <Table>
                      <TableHeader>
                        <TableRow>
                          <TableHead className="w-12">Fila</TableHead>
                          <TableHead className="w-16">PIN</TableHead>
                          <TableHead>Trabajador</TableHead>
                          <TableHead className="w-28">Acción</TableHead>
                          <TableHead>Revisión</TableHead>
                        </TableRow>
                      </TableHeader>
                      <TableBody>
                        {filas.map(f => (
                          <TableRow key={`${f.fila}-${f.pin}`} className={f.errores.length ? 'bg-rose-500/5' : ''}>
                            <TableCell className="font-mono text-muted-foreground">{f.fila}</TableCell>
                            <TableCell className="font-mono font-bold text-primary">{f.pin}</TableCell>
                            <TableCell>{f.nombre || '—'}</TableCell>
                            <TableCell>
                              <Badge className={`text-[10px] ${ACCION[f.accion].cls}`}>{ACCION[f.accion].label}</Badge>
                            </TableCell>
                            <TableCell>
                              <Mensajes errores={f.errores} avisos={f.avisos} />
                            </TableCell>
                          </TableRow>
                        ))}
                      </TableBody>
                    </Table>
                  </div>
                </div>
              )}
            </>
          )}
        </div>

        {!result && (
          <div className="flex items-center justify-between pt-4 border-t border-border/70 shrink-0">
            <Button size="sm" variant="outline" onClick={onClose} className="h-8 text-xs">
              Cancelar
            </Button>
            <Button
              size="sm"
              onClick={guardar}
              disabled={!preview || preview.con_errores > 0 || busy !== '' || preview.crear + preview.actualizar === 0}
              className="h-8 text-xs gap-1.5"
            >
              {busy === 'saving' ? (
                <>
                  <RefreshCw className="h-3.5 w-3.5 animate-spin" /> Guardando...
                </>
              ) : (
                <>
                  <Upload className="h-3.5 w-3.5" />
                  Guardar {nuevos} alta(s) y {preview?.actualizar ?? 0} actualización(es)
                </>
              )}
            </Button>
          </div>
        )}
      </div>
    </div>
  );
};
