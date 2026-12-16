import React from 'react';
import { FileText } from 'lucide-react';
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
    // Fecha local (México), no UTC: de noche toISOString() ya da la fecha de mañana.
    const filename = `${filenamePrefix}_${new Date().toLocaleDateString('en-CA', { timeZone: 'America/Mexico_City' })}.csv`;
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

    </div>
  );
};
