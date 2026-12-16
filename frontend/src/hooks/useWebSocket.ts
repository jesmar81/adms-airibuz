import { useState, useEffect, useRef, useCallback } from 'react';
import type { WebSocketEvent } from '@/types';

export type WSConnectionStatus = 'connecting' | 'connected' | 'disconnected';

interface UseWebSocketOptions {
  url?: string;
  onMessage?: (event: WebSocketEvent) => void;
  autoReconnect?: boolean;
  reconnectInterval?: number;
  /** Solo conecta con sesión iniciada (el servidor rechaza conexiones sin token vigente). */
  enabled?: boolean;
}

export function useWebSocket({
  url = '/api/v1/ws/attendances',
  onMessage,
  autoReconnect = true,
  reconnectInterval = 3000,
  enabled = true,
}: UseWebSocketOptions = {}) {
  const [status, setStatus] = useState<WSConnectionStatus>('connecting');
  const wsRef = useRef<WebSocket | null>(null);
  const reconnectTimeoutRef = useRef<number | null>(null);
  const onMessageRef = useRef(onMessage);
  const stoppedRef = useRef(false);

  useEffect(() => {
    onMessageRef.current = onMessage;
  }, [onMessage]);

  const connect = useCallback(() => {
    if (wsRef.current && (wsRef.current.readyState === WebSocket.OPEN || wsRef.current.readyState === WebSocket.CONNECTING)) {
      return;
    }

    try {
      setStatus('connecting');
      const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
      const host = window.location.host;
      const token = localStorage.getItem('adms_jwt_token') || '';
      const fullUrl = url.startsWith('ws') ? url : `${protocol}//${host}${url}${token ? `?token=${token}` : ''}`;

      const ws = new WebSocket(fullUrl);
      wsRef.current = ws;

      ws.onopen = () => {
        setStatus('connected');
        if (reconnectTimeoutRef.current) {
          window.clearTimeout(reconnectTimeoutRef.current);
          reconnectTimeoutRef.current = null;
        }
      };

      ws.onmessage = (event) => {
        try {
          const parsed = JSON.parse(event.data);
          onMessageRef.current?.(parsed);
        } catch {
          // Non-JSON message, heartbeat ping/pong
        }
      };

      ws.onclose = (ev) => {
        setStatus('disconnected');
        wsRef.current = null;
        // 1008: el servidor rechazó la sesión (vencida o inválida); reintentar no sirve.
        if (autoReconnect && !stoppedRef.current && ev.code !== 1008) {
          reconnectTimeoutRef.current = window.setTimeout(() => {
            connect();
          }, reconnectInterval);
        }
      };

      ws.onerror = () => {
        setStatus('disconnected');
        ws.close();
      };
    } catch {
      setStatus('disconnected');
    }
  }, [url, autoReconnect, reconnectInterval]);

  useEffect(() => {
    if (!enabled) {
      setStatus('disconnected');
      return;
    }
    stoppedRef.current = false;
    connect();
    return () => {
      stoppedRef.current = true;
      if (reconnectTimeoutRef.current) {
        window.clearTimeout(reconnectTimeoutRef.current);
      }
      if (wsRef.current) {
        wsRef.current.close();
      }
    };
  }, [connect, enabled]);

  const sendMessage = useCallback((msg: any) => {
    if (wsRef.current && wsRef.current.readyState === WebSocket.OPEN) {
      wsRef.current.send(typeof msg === 'string' ? msg : JSON.stringify(msg));
    }
  }, []);

  return { status, sendMessage, reconnect: connect };
}
