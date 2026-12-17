import { clsx, type ClassValue } from 'clsx';
import { twMerge } from 'tailwind-merge';

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

export function formatDateTime(dateStr: string | Date | null | undefined): string {
  if (!dateStr) return '—';
  try {
    const d = new Date(dateStr);
    return new Intl.DateTimeFormat('es-MX', {
      dateStyle: 'medium',
      timeStyle: 'medium',
      timeZone: 'America/Mexico_City',
    }).format(d);
  } catch {
    return String(dateStr);
  }
}

export function formatTime(dateStr: string | Date | null | undefined): string {
  if (!dateStr) return '—';
  try {
    const d = new Date(dateStr);
    return new Intl.DateTimeFormat('es-MX', {
      hour: '2-digit',
      minute: '2-digit',
      second: '2-digit',
      hour12: false,
      timeZone: 'America/Mexico_City',
    }).format(d);
  } catch {
    return String(dateStr);
  }
}

export function formatDate(dateStr: string | Date | null | undefined): string {
  if (!dateStr) return '—';
  try {
    // 'YYYY-MM-DD' es un día del calendario, no un instante: new Date('2026-12-15') es medianoche UTC
    // y en México se mostraría como el 14. Se fija al mediodía de México para que nunca cambie de día.
    const d = typeof dateStr === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(dateStr)
      ? new Date(`${dateStr}T12:00:00-06:00`)
      : new Date(dateStr);
    return new Intl.DateTimeFormat('es-MX', {
      year: 'numeric',
      month: 'short',
      day: 'numeric',
      timeZone: 'America/Mexico_City',
    }).format(d);
  } catch {
    return String(dateStr);
  }
}

/** Minutos enteros → "h:mm" (485 → "8:05"); "—" si no hay dato. Único formateador de tiempo. */
export function hm(minutes: number | null | undefined): string {
  if (minutes === null || minutes === undefined) return '—';
  const neg = minutes < 0;
  const m = Math.abs(Math.trunc(minutes));
  return `${neg ? '-' : ''}${Math.floor(m / 60)}:${String(m % 60).padStart(2, '0')}`;
}

/** "h:mm" o "hh:mm" → minutos enteros; null si el texto no es válido. */
export function parseHHMM(text: string): number | null {
  const t = text.trim();
  const m = /^(\d{1,2}):([0-5]\d)$/.exec(t);
  if (m) return Number(m[1]) * 60 + Number(m[2]);
  return /^\d+$/.test(t) ? Number(t) : null;
}

/** Zona horaria de la empresa. México no tiene horario de verano desde 2022: siempre UTC-6. */
export const MX_TZ = 'America/Mexico_City';
export const MX_OFFSET = '-06:00';

/** Fecha 'YYYY-MM-DD' en hora de México (no UTC: de noche toISOString() ya da el día siguiente). */
export function fechaMx(d: Date = new Date()): string {
  return d.toLocaleDateString('en-CA', { timeZone: MX_TZ });
}

/** Fecha de México sumando (o restando) días a hoy. */
export function fechaMxMasDias(dias: number): string {
  return fechaMx(new Date(Date.now() + dias * 86_400_000));
}

/** 'YYYY-MM-DDTHH:mm' de ahora en hora de México, para un <input type="datetime-local">. */
export function ahoraMxInput(): string {
  const p = Object.fromEntries(
    new Intl.DateTimeFormat('en-CA', {
      timeZone: MX_TZ, year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', hourCycle: 'h23',
    }).formatToParts(new Date()).map(x => [x.type, x.value]),
  );
  return `${p.year}-${p.month}-${p.day}T${p.hour}:${p.minute}`;
}
