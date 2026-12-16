import { useState, useEffect, useCallback, useRef } from 'react';
import { useWebSocket } from './useWebSocket';
import { getAttendances } from '@/api/attendances';
import type { AttendancePunch, WebSocketEvent } from '@/types';

export function useLiveAttendance(maxBuffer = 50, enabled = true) {
  const [punches, setPunches] = useState<AttendancePunch[]>([]);
  const [soundEnabled, setSoundEnabled] = useState(false);
  const audioRef = useRef<HTMLAudioElement | null>(null);

  // Cargar asistencias reales de la base de datos al montar
  useEffect(() => {
    if (!enabled) {
      setPunches([]);
      return;
    }
    let isMounted = true;
    getAttendances({ limit: maxBuffer })
      .then(res => {
        if (isMounted) {
          setPunches(res.items || []);
        }
      })
      .catch(() => {
        if (isMounted) {
          setPunches([]);
        }
      });
    return () => {
      isMounted = false;
    };
  }, [maxBuffer, enabled]);

  // Reproducir chime suave cuando entra una checada real si el sonido está habilitado
  const playChime = useCallback(() => {
    if (!soundEnabled) return;
    try {
      if (!audioRef.current) {
        const ctx = new (window.AudioContext || (window as any).webkitAudioContext)();
        const osc = ctx.createOscillator();
        const gain = ctx.createGain();
        osc.type = 'sine';
        osc.frequency.setValueAtTime(587.33, ctx.currentTime); // D5
        gain.gain.setValueAtTime(0.08, ctx.currentTime);
        gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + 0.3);
        osc.connect(gain);
        gain.connect(ctx.destination);
        osc.start();
        osc.stop(ctx.currentTime + 0.3);
      }
    } catch {
      // Audio no permitido sin interacción
    }
  }, [soundEnabled]);

  const handleWebSocketMessage = useCallback((event: WebSocketEvent) => {
    if (event.event === 'ATTENDANCE_PUNCH' && event.data) {
      setPunches(prev => {
        // Evitar duplicados por ID
        if (prev.some(p => p.id === event.data.id)) return prev;
        return [event.data, ...prev].slice(0, maxBuffer);
      });
      playChime();
    }
  }, [maxBuffer, playChime]);

  const { status: wsStatus, reconnect } = useWebSocket({
    url: '/api/v1/ws/attendances',
    onMessage: handleWebSocketMessage,
    enabled,
  });

  const clearFeed = useCallback(() => {
    setPunches([]);
  }, []);

  return {
    punches,
    wsStatus,
    soundEnabled,
    setSoundEnabled,
    clearFeed,
    injectSimulatedPunch: () => {},
    reconnect,
  };
}
