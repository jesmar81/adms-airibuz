import React, { useState, useRef } from 'react';
import {
  Upload,
  Download,
  FileSpreadsheet,
  CheckCircle2,
  AlertCircle,
  AlertTriangle,
  X,
  FileText,
  Users,
  RefreshCw,
  ArrowRight,
  ClipboardPaste,
} from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import {
  Table,
  TableHeader,
  TableBody,
  TableHead,
  TableRow,
  TableCell,
} from '@/components/ui/table';
import { downloadUserImportTemplate, importUsers } from '@/api/users';
import type { Device, UserImportRow, UserImportResponse } from '@/types';

interface UserImportModalProps {
  open: boolean;
  onClose: () => void;
  onSuccess: () => void;
  devices: Device[];
}

export const UserImportModal: React.FC<UserImportModalProps> = ({
  open,
  onClose,
  onSuccess,
  devices,
}) => {
  const [activeTab, setActiveTab] = useState<'file' | 'paste'>('file');
  const [pastedText, setPastedText] = useState('');
  const [parsedRows, setParsedRows] = useState<UserImportRow[]>([]);
  const [fileName, setFileName] = useState('');
  const [mode, setMode] = useState<'upsert' | 'create_only'>('upsert');
  const [selectedDeviceId, setSelectedDeviceId] = useState(devices[0]?.id || '');
  const [isDownloading, setIsDownloading] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [importResult, setImportResult] = useState<UserImportResponse | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);

  if (!open) return null;

  const handleDownloadTemplate = async () => {
    setIsDownloading(true);
    try {
      const blob = await downloadUserImportTemplate();
      const url = window.URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = 'plantilla_trabajadores.csv';
      document.body.appendChild(a);
      a.click();
      window.URL.revokeObjectURL(url);
      document.body.removeChild(a);
    } catch (err: any) {
      setErrorMessage(err?.message || 'Error al descargar plantilla CSV');
    } finally {
      setIsDownloading(false);
    }
  };

  const parseCSVLine = (line: string, delimiter: string = ','): string[] => {
    const result: string[] = [];
    let cur = '';
    let inQuotes = false;
    for (let i = 0; i < line.length; i++) {
      const ch = line[i];
      if (ch === '"') {
        inQuotes = !inQuotes;
      } else if (ch === delimiter && !inQuotes) {
        result.push(cur.trim());
        cur = '';
      } else {
        cur += ch;
      }
    }
    result.push(cur.trim());
    return result;
  };

  const processRawText = (rawContent: string, isTabDelimited: boolean = false) => {
    setErrorMessage(null);
    setImportResult(null);
    const lines = rawContent
      .split(/\r?\n/)
      .map(l => l.trim())
      .filter(l => l.length > 0);

    if (lines.length === 0) {
      setErrorMessage('El contenido proporcionado está vacío.');
      setParsedRows([]);
      return;
    }

    // Detect delimiter
    const firstLine = lines[0];
    let delimiter = ',';
    if (isTabDelimited || firstLine.includes('\t')) {
      delimiter = '\t';
    } else if (firstLine.includes(';') && !firstLine.includes(',')) {
      delimiter = ';';
    }

    const headerParts = parseCSVLine(firstLine.toLowerCase(), delimiter).map(h => h.replace(/["']/g, ''));
    const isHeader =
      headerParts.includes('pin') ||
      headerParts.includes('nombre') ||
      headerParts.includes('nombres') ||
      headerParts.includes('fecha_alta');

    const dataLines = isHeader ? lines.slice(1) : lines;
    const rows: UserImportRow[] = [];

    // Map column indices
    let colMap: Record<string, number> = {};
    if (isHeader) {
      headerParts.forEach((h, idx) => {
        colMap[h] = idx;
      });
    } else {
      // Default order: pin, numero_trabajador, nombres, apellido_paterno, apellido_materno, fecha_alta, turno, salario_diario, rfc, curp
      colMap = {
        pin: 0,
        numero_trabajador: 1,
        nombres: 2,
        apellido_paterno: 3,
        apellido_materno: 4,
        fecha_alta: 5,
        turno: 6,
        salario_diario: 7,
        salario_diario_cotizacion: 8,
        rfc: 9,
        curp: 10,
        nss_imss: 11,
        fecha_nacimiento: 12,
        card: 13,
      };
    }

    const getVal = (parts: string[], key: string): string => {
      const idx = colMap[key];
      return idx !== undefined && parts[idx] !== undefined ? parts[idx].replace(/^["']|["']$/g, '').trim() : '';
    };

    for (const line of dataLines) {
      const parts = parseCSVLine(line, delimiter);
      const pin = getVal(parts, 'pin') || parts[0] || '';
      if (!pin) continue;

      const salarioRaw = getVal(parts, 'salario_diario');
      const sbcRaw = getVal(parts, 'salario_diario_cotizacion');

      rows.push({
        pin,
        numero_trabajador: getVal(parts, 'numero_trabajador') || undefined,
        nombres: getVal(parts, 'nombres') || undefined,
        apellido_paterno: getVal(parts, 'apellido_paterno') || undefined,
        apellido_materno: getVal(parts, 'apellido_materno') || undefined,
        nombre_completo: getVal(parts, 'nombre') || getVal(parts, 'nombre_completo') || undefined,
        fecha_alta: getVal(parts, 'fecha_alta') || undefined,
        turno: getVal(parts, 'turno') || undefined,
        salario_diario: salarioRaw ? parseFloat(salarioRaw) : undefined,
        salario_diario_cotizacion: sbcRaw ? parseFloat(sbcRaw) : undefined,
        rfc: getVal(parts, 'rfc') || undefined,
        curp: getVal(parts, 'curp') || undefined,
        nss_imss: getVal(parts, 'nss_imss') || getVal(parts, 'nss') || undefined,
        fecha_nacimiento: getVal(parts, 'fecha_nacimiento') || undefined,
        card: getVal(parts, 'card') || undefined,
        direccion_calle: getVal(parts, 'direccion_calle') || getVal(parts, 'calle') || undefined,
        colonia: getVal(parts, 'colonia') || undefined,
        codigo_postal: getVal(parts, 'codigo_postal') || getVal(parts, 'cp') || undefined,
        municipio_alcaldia: getVal(parts, 'municipio_alcaldia') || getVal(parts, 'municipio') || undefined,
        estado: getVal(parts, 'estado') || undefined,
      });
    }

    setParsedRows(rows);
    if (rows.length === 0) {
      setErrorMessage('No se pudieron extraer registros válidos. Verifica que las columnas incluyan al menos el PIN.');
    }
  };

  const handleFileUpload = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setFileName(file.name);
    const reader = new FileReader();
    reader.onload = evt => {
      const text = (evt.target?.result as string) || '';
      processRawText(text, false);
    };
    reader.readAsText(file, 'UTF-8');
  };

  const handlePasteChange = (e: React.ChangeEvent<HTMLTextAreaElement>) => {
    const val = e.target.value;
    setPastedText(val);
    processRawText(val, true);
  };

  const handleSubmitImport = async () => {
    if (parsedRows.length === 0) return;
    setIsSubmitting(true);
    setErrorMessage(null);
    try {
      const res = await importUsers({
        users: parsedRows,
        default_device_id: selectedDeviceId || undefined,
        mode,
      });
      setImportResult(res);
      onSuccess();
    } catch (err: any) {
      setErrorMessage(err?.message || 'Error al procesar la importación masiva');
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleReset = () => {
    setParsedRows([]);
    setImportResult(null);
    setPastedText('');
    setFileName('');
    if (fileInputRef.current) fileInputRef.current.value = '';
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 backdrop-blur-sm p-4 overflow-y-auto">
      <div className="relative w-full max-w-4xl rounded-2xl border border-border/80 bg-card p-6 shadow-2xl transition-all my-8 max-h-[90vh] flex flex-col">
        {/* Header */}
        <div className="flex items-center justify-between pb-4 border-b border-border/70 shrink-0">
          <div className="flex items-center gap-3">
            <div className="rounded-xl bg-primary/10 p-2.5 text-primary">
              <Users className="h-5 w-5" />
            </div>
            <div>
              <h2 className="text-base font-bold text-foreground">Importador de Colaboradores</h2>
              <p className="text-xs text-muted-foreground">
                Carga masiva desde archivo CSV o pegando directamente desde Excel con auto-asignación de turnos y sincronización PUSH
              </p>
            </div>
          </div>
          <div className="flex items-center gap-2">
            <Button
              size="sm"
              variant="outline"
              onClick={handleDownloadTemplate}
              disabled={isDownloading}
              className="h-8 text-xs gap-1.5 border-border hover:bg-muted/50"
            >
              <Download className="h-3.5 w-3.5 text-primary" />
              {isDownloading ? 'Descargando...' : 'Descargar Plantilla CSV'}
            </Button>
            <button
              onClick={onClose}
              className="rounded-lg p-1.5 text-muted-foreground hover:bg-muted/60 hover:text-foreground"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
        </div>

        {/* Content Body */}
        <div className="flex-1 overflow-y-auto py-4 space-y-4 text-xs">
          {errorMessage && (
            <div className="rounded-xl border border-rose-500/30 bg-rose-500/10 p-3 text-xs text-rose-400 flex items-center gap-2">
              <AlertCircle className="h-4 w-4 shrink-0" />
              <span>{errorMessage}</span>
            </div>
          )}

          {/* Import Result Screen */}
          {importResult ? (
            <div className="space-y-4">
              <div className="rounded-xl border border-emerald-500/30 bg-emerald-500/10 p-4">
                <div className="flex items-center gap-2 text-emerald-400 font-semibold mb-2">
                  <CheckCircle2 className="h-5 w-5" />
                  <span>Importación completada con éxito</span>
                </div>
                <div className="grid grid-cols-4 gap-2 text-center mt-3">
                  <div className="rounded-lg bg-background/50 p-2 border border-border/50">
                    <p className="text-muted-foreground">Total Procesados</p>
                    <p className="text-lg font-bold text-foreground">{importResult.total_procesados}</p>
                  </div>
                  <div className="rounded-lg bg-background/50 p-2 border border-border/50">
                    <p className="text-emerald-400">Creados</p>
                    <p className="text-lg font-bold text-emerald-400">{importResult.creados}</p>
                  </div>
                  <div className="rounded-lg bg-background/50 p-2 border border-border/50">
                    <p className="text-sky-400">Actualizados</p>
                    <p className="text-lg font-bold text-sky-400">{importResult.actualizados}</p>
                  </div>
                  <div className="rounded-lg bg-background/50 p-2 border border-border/50">
                    <p className="text-rose-400">Errores</p>
                    <p className="text-lg font-bold text-rose-400">{importResult.errores}</p>
                  </div>
                </div>
              </div>

              {/* Table of results */}
              <div className="rounded-xl border border-border/80 overflow-hidden max-h-60 overflow-y-auto">
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead>PIN</TableHead>
                      <TableHead>Colaborador</TableHead>
                      <TableHead>Acción</TableHead>
                      <TableHead>Detalle</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {importResult.detalles.map((d, i) => (
                      <TableRow key={i}>
                        <TableCell className="font-mono font-bold">{d.pin}</TableCell>
                        <TableCell>{d.name || '-'}</TableCell>
                        <TableCell>
                          <Badge
                            className={`text-[10px] ${
                              d.action === 'creado'
                                ? 'bg-emerald-500/20 text-emerald-400 border-emerald-500/30'
                                : d.action === 'actualizado'
                                ? 'bg-sky-500/20 text-sky-400 border-sky-500/30'
                                : 'bg-rose-500/20 text-rose-400 border-rose-500/30'
                            }`}
                          >
                            {d.action.toUpperCase()}
                          </Badge>
                        </TableCell>
                        <TableCell className="text-muted-foreground">{d.message}</TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </div>

              <div className="flex justify-end gap-2 pt-2">
                <Button size="sm" variant="outline" onClick={handleReset} className="h-8 text-xs">
                  Nueva Importación
                </Button>
                <Button size="sm" onClick={onClose} className="h-8 text-xs bg-primary text-primary-foreground">
                  Finalizar & Cerrar
                </Button>
              </div>
            </div>
          ) : (
            <>
              {/* Settings bar */}
              <div className="grid grid-cols-1 md:grid-cols-2 gap-3 p-3 rounded-xl border border-border/60 bg-muted/20">
                <div className="space-y-1">
                  <label className="font-semibold text-foreground">Comportamiento con PIN existente:</label>
                  <div className="flex items-center gap-2">
                    <button
                      type="button"
                      onClick={() => setMode('upsert')}
                      className={`px-2.5 py-1 rounded-lg text-xs transition-colors ${
                        mode === 'upsert'
                          ? 'bg-primary text-primary-foreground font-semibold'
                          : 'bg-background text-muted-foreground hover:text-foreground'
                      }`}
                    >
                      Actualizar datos (Upsert)
                    </button>
                    <button
                      type="button"
                      onClick={() => setMode('create_only')}
                      className={`px-2.5 py-1 rounded-lg text-xs transition-colors ${
                        mode === 'create_only'
                          ? 'bg-primary text-primary-foreground font-semibold'
                          : 'bg-background text-muted-foreground hover:text-foreground'
                      }`}
                    >
                      Omitir existentes
                    </button>
                  </div>
                </div>

                {devices.length > 1 && (
                  <div className="space-y-1">
                    <label className="font-semibold text-foreground">Terminal Destino:</label>
                    <select
                      value={selectedDeviceId}
                      onChange={e => setSelectedDeviceId(e.target.value)}
                      className="w-full rounded-lg border border-border bg-background px-2.5 py-1 text-xs"
                    >
                      {devices.map(d => (
                        <option key={d.id} value={d.id}>
                          {d.alias || d.sn} ({d.ip_address})
                        </option>
                      ))}
                    </select>
                  </div>
                )}
              </div>

              {/* Input Method Tabs */}
              <div className="flex border-b border-border/70 gap-4">
                <button
                  type="button"
                  onClick={() => setActiveTab('file')}
                  className={`pb-2 font-semibold flex items-center gap-1.5 transition-colors border-b-2 -mb-[2px] ${
                    activeTab === 'file'
                      ? 'border-primary text-primary'
                      : 'border-transparent text-muted-foreground hover:text-foreground'
                  }`}
                >
                  <FileSpreadsheet className="h-4 w-4" />
                  Subir Archivo CSV
                </button>
                <button
                  type="button"
                  onClick={() => setActiveTab('paste')}
                  className={`pb-2 font-semibold flex items-center gap-1.5 transition-colors border-b-2 -mb-[2px] ${
                    activeTab === 'paste'
                      ? 'border-primary text-primary'
                      : 'border-transparent text-muted-foreground hover:text-foreground'
                  }`}
                >
                  <ClipboardPaste className="h-4 w-4" />
                  Copiar y Pegar desde Excel
                </button>
              </div>

              {activeTab === 'file' ? (
                <div
                  onClick={() => fileInputRef.current?.click()}
                  className="rounded-xl border-2 border-dashed border-border/80 p-8 text-center hover:border-primary/60 cursor-pointer bg-muted/10 transition-colors"
                >
                  <input
                    ref={fileInputRef}
                    type="file"
                    accept=".csv,.txt"
                    onChange={handleFileUpload}
                    className="hidden"
                  />
                  <Upload className="h-8 w-8 text-primary mx-auto mb-2 opacity-80" />
                  <p className="font-semibold text-foreground">
                    {fileName ? fileName : 'Haz clic o arrastra aquí tu archivo CSV'}
                  </p>
                  <p className="text-muted-foreground text-[11px] mt-1">
                    Formato admitido: CSV separado por comas o punto y coma (UTF-8)
                  </p>
                </div>
              ) : (
                <div className="space-y-2">
                  <textarea
                    rows={6}
                    value={pastedText}
                    onChange={handlePasteChange}
                    placeholder={`Copia filas desde tu archivo de Excel (Ctrl+C) y pégalas aquí (Ctrl+V)...\nEjemplo:\n101\tEMP-101\tJUAN CARLOS\tPEREZ\tLOPEZ\t2023-01-15\tTurno General\t450.00`}
                    className="w-full rounded-xl border border-border bg-background p-3 text-xs font-mono text-foreground focus:border-primary focus:outline-none"
                  />
                  <p className="text-muted-foreground text-[11px]">
                    Soporta tabulaciones nativas de Excel. La primera fila puede incluir cabeceras.
                  </p>
                </div>
              )}

              {/* Data Preview */}
              {parsedRows.length > 0 && (
                <div className="space-y-2 pt-2">
                  <div className="flex items-center justify-between">
                    <p className="font-semibold text-foreground">
                      Vista Previa de Registros Detectados ({parsedRows.length} trabajadores)
                    </p>
                    <Button size="sm" variant="ghost" onClick={handleReset} className="h-6 text-xs text-rose-400">
                      Limpiar
                    </Button>
                  </div>

                  <div className="rounded-xl border border-border/80 overflow-hidden max-h-56 overflow-y-auto">
                    <Table>
                      <TableHeader>
                        <TableRow>
                          <TableHead>PIN</TableHead>
                          <TableHead>Nombre</TableHead>
                          <TableHead>Fecha Alta</TableHead>
                          <TableHead>Turno</TableHead>
                          <TableHead>Salario D.</TableHead>
                          <TableHead>RFC / CURP</TableHead>
                        </TableRow>
                      </TableHeader>
                      <TableBody>
                        {parsedRows.slice(0, 50).map((r, idx) => (
                          <TableRow key={idx}>
                            <TableCell className="font-mono font-bold text-primary">{r.pin}</TableCell>
                            <TableCell>
                              {r.nombre_completo || `${r.nombres || ''} ${r.apellido_paterno || ''}`.trim() || '-'}
                            </TableCell>
                            <TableCell>{r.fecha_alta || 'Hoy'}</TableCell>
                            <TableCell>{r.turno || 'Turno General'}</TableCell>
                            <TableCell>{r.salario_diario ? `$${r.salario_diario.toFixed(2)}` : '-'}</TableCell>
                            <TableCell className="text-muted-foreground">{r.rfc || r.curp || '-'}</TableCell>
                          </TableRow>
                        ))}
                      </TableBody>
                    </Table>
                  </div>
                  {parsedRows.length > 50 && (
                    <p className="text-[11px] text-muted-foreground text-center">
                      Mostrando los primeros 50 registros de {parsedRows.length}.
                    </p>
                  )}
                </div>
              )}
            </>
          )}
        </div>

        {/* Footer */}
        {!importResult && (
          <div className="flex items-center justify-between pt-4 border-t border-border/70 shrink-0">
            <Button size="sm" variant="outline" onClick={onClose} className="h-8 text-xs">
              Cancelar
            </Button>
            <Button
              size="sm"
              onClick={handleSubmitImport}
              disabled={parsedRows.length === 0 || isSubmitting}
              className="h-8 text-xs bg-primary text-primary-foreground gap-1.5 shadow-sm"
            >
              {isSubmitting ? (
                <>
                  <RefreshCw className="h-3.5 w-3.5 animate-spin" />
                  Importando...
                </>
              ) : (
                <>
                  <Upload className="h-3.5 w-3.5" />
                  Importar {parsedRows.length} Colaboradores
                </>
              )}
            </Button>
          </div>
        )}
      </div>
    </div>
  );
};
