import React, { useState, useRef } from 'react';
import {
  Upload,
  Download,
  FileSpreadsheet,
  CheckCircle2,
  AlertCircle,
  X,
  RefreshCw,
  ClipboardPaste,
  Calendar,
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
import { downloadVacationImportTemplate, importVacationBalances } from '@/api/vacations';
import type { VacationInitialBalanceItem, VacationImportResponse } from '@/types';

interface VacationImportModalProps {
  open: boolean;
  onClose: () => void;
  onSuccess: () => void;
}

export const VacationImportModal: React.FC<VacationImportModalProps> = ({
  open,
  onClose,
  onSuccess,
}) => {
  const [activeTab, setActiveTab] = useState<'file' | 'paste'>('file');
  const [pastedText, setPastedText] = useState('');
  const [parsedItems, setParsedItems] = useState<VacationInitialBalanceItem[]>([]);
  const [fileName, setFileName] = useState('');
  const [fechaCorteDefault, setFechaCorteDefault] = useState(new Date().toISOString().substring(0, 10));
  const [isDownloading, setIsDownloading] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [importResult, setImportResult] = useState<VacationImportResponse | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);

  if (!open) return null;

  const handleDownloadTemplate = async () => {
    setIsDownloading(true);
    try {
      const blob = await downloadVacationImportTemplate();
      const url = window.URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = 'plantilla_vacaciones_restantes.csv';
      document.body.appendChild(a);
      a.click();
      window.URL.revokeObjectURL(url);
      document.body.removeChild(a);
    } catch (err: any) {
      setErrorMessage(err?.message || 'Error al descargar plantilla CSV de vacaciones');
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
      setParsedItems([]);
      return;
    }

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
      headerParts.includes('saldo') ||
      headerParts.includes('dias_saldo_restante') ||
      headerParts.includes('dias_restantes');

    const dataLines = isHeader ? lines.slice(1) : lines;
    const items: VacationInitialBalanceItem[] = [];

    let colMap: Record<string, number> = {};
    if (isHeader) {
      headerParts.forEach((h, idx) => {
        colMap[h] = idx;
      });
    } else {
      // Default order: pin, numero_trabajador, nombre_referencia, dias_saldo_restante, fecha_corte, observaciones
      colMap = {
        pin: 0,
        numero_trabajador: 1,
        nombre_referencia: 2,
        dias_saldo_restante: 3,
        fecha_corte: 4,
        observaciones: 5,
      };
    }

    const getVal = (parts: string[], key: string): string => {
      const idx = colMap[key];
      return idx !== undefined && parts[idx] !== undefined ? parts[idx].replace(/^["']|["']$/g, '').trim() : '';
    };

    for (const line of dataLines) {
      const parts = parseCSVLine(line, delimiter);
      let pin = '';
      let numTrabajador = '';
      let saldoRaw = '';
      let fCorte = '';
      let obs = '';

      if (isHeader) {
        pin = getVal(parts, 'pin');
        numTrabajador = getVal(parts, 'numero_trabajador');
        saldoRaw =
          getVal(parts, 'dias_saldo_restante') ||
          getVal(parts, 'dias_restantes') ||
          getVal(parts, 'saldo') ||
          getVal(parts, 'dias');
        fCorte = getVal(parts, 'fecha_corte');
        obs = getVal(parts, 'observaciones');
      } else {
        if (parts.length === 2) {
          pin = parts[0];
          saldoRaw = parts[1];
        } else if (parts.length === 3) {
          pin = parts[0];
          numTrabajador = parts[1];
          saldoRaw = parts[2];
        } else if (parts.length >= 4) {
          pin = parts[0];
          numTrabajador = parts[1];
          saldoRaw = parts[3];
          fCorte = parts[4] || '';
          obs = parts[5] || '';
        }
      }

      if (!pin && !numTrabajador) continue;
      const saldo = parseFloat(saldoRaw) || 0;

      items.push({
        pin: pin || undefined,
        numero_trabajador: numTrabajador || undefined,
        dias_saldo_restante: saldo,
        fecha_corte: fCorte || fechaCorteDefault,
        observaciones: obs || 'Carga inicial de saldo restante',
      });
    }

    setParsedItems(items);
    if (items.length === 0) {
      setErrorMessage('No se pudieron extraer registros válidos. Verifica que las columnas incluyan al menos el PIN y los días restantes.');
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
    if (parsedItems.length === 0) return;
    setIsSubmitting(true);
    setErrorMessage(null);
    try {
      const res = await importVacationBalances({
        items: parsedItems,
        fecha_corte_default: fechaCorteDefault,
      });
      setImportResult(res);
      onSuccess();
    } catch (err: any) {
      setErrorMessage(err?.message || 'Error al procesar la importación de saldos de vacaciones');
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleReset = () => {
    setParsedItems([]);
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
            <div className="rounded-xl bg-amber-500/10 p-2.5 text-amber-500">
              <FileSpreadsheet className="h-5 w-5" />
            </div>
            <div>
              <h2 className="text-base font-bold text-foreground">Importar Vacaciones Restantes</h2>
              <p className="text-xs text-muted-foreground">
                Carga el saldo disponible inicial de tus colaboradores. El sistema calculará automáticamente los días gozados históricos y construirá el kárdex normativo.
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
              <Download className="h-3.5 w-3.5 text-amber-500" />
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
                  <span>Saldos de vacaciones importados correctamente</span>
                </div>
                <div className="grid grid-cols-3 gap-2 text-center mt-3">
                  <div className="rounded-lg bg-background/50 p-2 border border-border/50">
                    <p className="text-muted-foreground">Total Procesados</p>
                    <p className="text-lg font-bold text-foreground">{importResult.total_procesados}</p>
                  </div>
                  <div className="rounded-lg bg-background/50 p-2 border border-border/50">
                    <p className="text-emerald-400">Saldos Asignados</p>
                    <p className="text-lg font-bold text-emerald-400">{importResult.actualizados}</p>
                  </div>
                  <div className="rounded-lg bg-background/50 p-2 border border-border/50">
                    <p className="text-rose-400">Errores / No encontrados</p>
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
                      <TableHead>Saldo Asignado</TableHead>
                      <TableHead>Gozados Previos</TableHead>
                      <TableHead>Estado</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {importResult.detalles.map((d, i) => (
                      <TableRow key={i}>
                        <TableCell className="font-mono font-bold">{d.pin}</TableCell>
                        <TableCell>{d.employee_name || '-'}</TableCell>
                        <TableCell className="font-bold text-amber-500">
                          {d.dias_saldo_asignado !== null ? `${d.dias_saldo_asignado} d` : '-'}
                        </TableCell>
                        <TableCell className="text-muted-foreground">
                          {d.dias_disfrutados_historicos !== null ? `${d.dias_disfrutados_historicos} d` : '-'}
                        </TableCell>
                        <TableCell>
                          <Badge
                            className={`text-[10px] ${
                              d.success
                                ? 'bg-emerald-500/20 text-emerald-400 border-emerald-500/30'
                                : 'bg-rose-500/20 text-rose-400 border-rose-500/30'
                            }`}
                          >
                            {d.success ? 'APLICADO' : 'ERROR'}
                          </Badge>
                        </TableCell>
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
              {/* Fecha de Corte */}
              <div className="flex items-center gap-3 p-3 rounded-xl border border-border/60 bg-muted/20">
                <Calendar className="h-4 w-4 text-amber-500 shrink-0" />
                <div className="flex-1">
                  <label className="font-semibold text-foreground">Fecha de Corte para Antigüedad y Saldos:</label>
                  <p className="text-[11px] text-muted-foreground">
                    Los derechos y periodos de vacaciones se calcularán tomando como referencia esta fecha.
                  </p>
                </div>
                <input
                  type="date"
                  value={fechaCorteDefault}
                  onChange={e => setFechaCorteDefault(e.target.value)}
                  className="rounded-lg border border-border bg-background px-3 py-1.5 text-xs text-foreground focus:border-primary focus:outline-none"
                />
              </div>

              {/* Input Method Tabs */}
              <div className="flex border-b border-border/70 gap-4">
                <button
                  type="button"
                  onClick={() => setActiveTab('file')}
                  className={`pb-2 font-semibold flex items-center gap-1.5 transition-colors border-b-2 -mb-[2px] ${
                    activeTab === 'file'
                      ? 'border-amber-500 text-amber-500'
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
                      ? 'border-amber-500 text-amber-500'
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
                  className="rounded-xl border-2 border-dashed border-border/80 p-8 text-center hover:border-amber-500/60 cursor-pointer bg-muted/10 transition-colors"
                >
                  <input
                    ref={fileInputRef}
                    type="file"
                    accept=".csv,.txt"
                    onChange={handleFileUpload}
                    className="hidden"
                  />
                  <Upload className="h-8 w-8 text-amber-500 mx-auto mb-2 opacity-80" />
                  <p className="font-semibold text-foreground">
                    {fileName ? fileName : 'Haz clic o arrastra aquí tu archivo CSV con los saldos restantes'}
                  </p>
                  <p className="text-muted-foreground text-[11px] mt-1">
                    Columnas requeridas: pin, dias_saldo_restante
                  </p>
                </div>
              ) : (
                <div className="space-y-2">
                  <textarea
                    rows={6}
                    value={pastedText}
                    onChange={handlePasteChange}
                    placeholder={`Copia filas desde tu archivo de nómina/Excel (Ctrl+C) y pégalas aquí (Ctrl+V)...\nEjemplo:\n101\t10.0\n102\t6.0`}
                    className="w-full rounded-xl border border-border bg-background p-3 text-xs font-mono text-foreground focus:border-amber-500 focus:outline-none"
                  />
                  <p className="text-muted-foreground text-[11px]">
                    Soporta tabulaciones de Excel. Puedes pegar las columnas PIN y Días Restantes directamente.
                  </p>
                </div>
              )}

              {/* Data Preview */}
              {parsedItems.length > 0 && (
                <div className="space-y-2 pt-2">
                  <div className="flex items-center justify-between">
                    <p className="font-semibold text-foreground">
                      Vista Previa de Saldos a Asignar ({parsedItems.length} colaboradores)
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
                          <TableHead>No. Trabajador</TableHead>
                          <TableHead>Días Saldo Restante</TableHead>
                          <TableHead>Fecha Corte</TableHead>
                          <TableHead>Observaciones</TableHead>
                        </TableRow>
                      </TableHeader>
                      <TableBody>
                        {parsedItems.slice(0, 50).map((it, idx) => (
                          <TableRow key={idx}>
                            <TableCell className="font-mono font-bold text-amber-500">{it.pin || '-'}</TableCell>
                            <TableCell>{it.numero_trabajador || '-'}</TableCell>
                            <TableCell className="font-bold">{it.dias_saldo_restante} d</TableCell>
                            <TableCell>{it.fecha_corte || fechaCorteDefault}</TableCell>
                            <TableCell className="text-muted-foreground">{it.observaciones || '-'}</TableCell>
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

        {/* Footer */}
        {!importResult && (
          <div className="flex items-center justify-between pt-4 border-t border-border/70 shrink-0">
            <Button size="sm" variant="outline" onClick={onClose} className="h-8 text-xs">
              Cancelar
            </Button>
            <Button
              size="sm"
              onClick={handleSubmitImport}
              disabled={parsedItems.length === 0 || isSubmitting}
              className="h-8 text-xs bg-amber-600 text-white hover:bg-amber-700 gap-1.5 shadow-sm"
            >
              {isSubmitting ? (
                <>
                  <RefreshCw className="h-3.5 w-3.5 animate-spin" />
                  Asignando Saldos...
                </>
              ) : (
                <>
                  <Upload className="h-3.5 w-3.5" />
                  Asignar Saldos ({parsedItems.length} colaboradores)
                </>
              )}
            </Button>
          </div>
        )}
      </div>
    </div>
  );
};
