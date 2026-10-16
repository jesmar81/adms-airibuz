import React from 'react';
import { Download, FileText, FileSpreadsheet } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { exportSummariesCSV } from '@/api/reports';
import type { AttendanceSummary } from '@/types';

interface ExportButtonsProps {
  data: AttendanceSummary[];
  filenamePrefix?: string;
}

export const ExportButtons: React.FC<ExportButtonsProps> = ({
  data,
  filenamePrefix = 'asistencia_adms',
}) => {
  const handleExportCSV = () => {
    const filename = `${filenamePrefix}_${new Date().toISOString().substring(0, 10)}.csv`;
    exportSummariesCSV(data, filename);
  };

  const handleExportExcel = () => {
    // For Excel export, we provide standard CSV with BOM formatted for Excel
    const filename = `${filenamePrefix}_${new Date().toISOString().substring(0, 10)}.csv`;
    exportSummariesCSV(data, filename);
  };

  return (
    <div className="flex items-center space-x-2">
      <Button
        variant="outline"
        size="sm"
        onClick={handleExportCSV}
        disabled={data.length === 0}
        className="h-8 text-xs flex items-center gap-1.5 border-border/80 hover:border-primary/40 hover:text-primary"
      >
        <FileText className="h-3.5 w-3.5" />
        Exportar CSV
      </Button>

      <Button
        size="sm"
        onClick={handleExportExcel}
        disabled={data.length === 0}
        className="h-8 text-xs bg-emerald-600 hover:bg-emerald-500 text-white shadow-sm flex items-center gap-1.5"
      >
        <FileSpreadsheet className="h-3.5 w-3.5" />
        Exportar Nómina Excel
      </Button>
    </div>
  );
};
