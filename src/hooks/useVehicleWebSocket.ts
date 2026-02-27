"use client";

/**
 * WebSocket hook a jármű szerver kommunikációhoz
 * Kezeli a kapcsolatot, az üzeneteket és az újracsatlakozást
 */

import { useCallback, useEffect, useRef, useState } from "react";

export interface TelemetryData {
  left_rpm: number;
  right_rpm: number;
  voltage: number;
  battery_pct: number;
}

export interface AlertMessage {
  message: string;
  ts: string;
}

export interface GpioState {
  pin: number;
  state: boolean;
}

export interface VehicleState {
  connected: boolean;
  telemetry: TelemetryData;
  alerts: AlertMessage[];
  gpioStates: Record<number, boolean>;
}

interface UseVehicleWebSocketOptions {
  url: string;
  reconnectInterval?: number;
  maxAlerts?: number;
}

interface UseVehicleWebSocketReturn {
  state: VehicleState;
  sendDrive: (left: number, right: number) => void;
  sendCamera: (pan: number, tilt: number) => void;
  sendGpio: (pin: number, state: boolean) => void;
  sendMedia: (video: boolean, audio: boolean, micMuted: boolean) => void;
  clearAlerts: () => void;
}

const DEFAULT_TELEMETRY: TelemetryData = {
  left_rpm: 0,
  right_rpm: 0,
  voltage: 0,
  battery_pct: 0,
};

export function useVehicleWebSocket({
  url,
  reconnectInterval = 3000,
  maxAlerts = 3,
}: UseVehicleWebSocketOptions): UseVehicleWebSocketReturn {
  const wsRef = useRef<WebSocket | null>(null);
  const reconnectTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const mountedRef = useRef(true);
  // Ref a connect függvényhez, hogy a closure-okban mindig az aktuális verziót hívjuk
  const connectRef = useRef<() => void>(() => {});

  const [state, setState] = useState<VehicleState>({
    connected: false,
    telemetry: DEFAULT_TELEMETRY,
    alerts: [],
    gpioStates: {},
  });

  const sendMessage = useCallback((msg: object) => {
    if (wsRef.current?.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify(msg));
    }
  }, []);

  const handleMessage = useCallback(
    (msg: Record<string, unknown>) => {
      const type = msg.type as string;

      if (type === "telemetry") {
        setState((prev) => ({
          ...prev,
          telemetry: {
            left_rpm: (msg.left_rpm as number) ?? 0,
            right_rpm: (msg.right_rpm as number) ?? 0,
            voltage: (msg.voltage as number) ?? 0,
            battery_pct: (msg.battery_pct as number) ?? 0,
          },
        }));
      } else if (type === "alert") {
        const newAlert: AlertMessage = {
          message: (msg.message as string) ?? "",
          ts: (msg.ts as string) ?? new Date().toISOString(),
        };
        setState((prev) => ({
          ...prev,
          alerts: [newAlert, ...prev.alerts].slice(0, maxAlerts),
        }));
      } else if (type === "gpio_state") {
        const pin = msg.pin as number;
        const pinState = msg.state as boolean;
        setState((prev) => ({
          ...prev,
          gpioStates: { ...prev.gpioStates, [pin]: pinState },
        }));
      }
    },
    [maxAlerts]
  );

  // handleMessage ref, hogy a connect closure mindig az aktuálisat használja
  const handleMessageRef = useRef(handleMessage);
  useEffect(() => {
    handleMessageRef.current = handleMessage;
  }, [handleMessage]);

  const connect = useCallback(() => {
    if (!mountedRef.current) return;

    try {
      const ws = new WebSocket(url);
      wsRef.current = ws;

      ws.onopen = () => {
        if (!mountedRef.current) return;
        setState((prev) => ({ ...prev, connected: true }));
        if (reconnectTimerRef.current) {
          clearTimeout(reconnectTimerRef.current);
          reconnectTimerRef.current = null;
        }
      };

      ws.onclose = () => {
        if (!mountedRef.current) return;
        setState((prev) => ({ ...prev, connected: false }));
        // Automatikus újracsatlakozás ref-en keresztül
        reconnectTimerRef.current = setTimeout(() => {
          if (mountedRef.current) connectRef.current();
        }, reconnectInterval);
      };

      ws.onerror = (err) => {
        console.error("WebSocket hiba:", err);
      };

      ws.onmessage = (event) => {
        if (!mountedRef.current) return;
        try {
          const msg = JSON.parse(event.data as string) as Record<string, unknown>;
          handleMessageRef.current(msg);
        } catch (e) {
          console.error("WebSocket üzenet parse hiba:", e);
        }
      };
    } catch (e) {
      console.error("WebSocket kapcsolódási hiba:", e);
      reconnectTimerRef.current = setTimeout(() => {
        if (mountedRef.current) connectRef.current();
      }, reconnectInterval);
    }
  }, [url, reconnectInterval]);

  // connect ref frissítése
  useEffect(() => {
    connectRef.current = connect;
  }, [connect]);

  useEffect(() => {
    mountedRef.current = true;
    connect();

    return () => {
      mountedRef.current = false;
      if (reconnectTimerRef.current) {
        clearTimeout(reconnectTimerRef.current);
      }
      if (wsRef.current) {
        wsRef.current.close();
      }
    };
  }, [connect]);

  const sendDrive = useCallback(
    (left: number, right: number) => {
      sendMessage({ type: "drive", left, right });
    },
    [sendMessage]
  );

  const sendCamera = useCallback(
    (pan: number, tilt: number) => {
      sendMessage({ type: "camera", pan, tilt });
    },
    [sendMessage]
  );

  const sendGpio = useCallback(
    (pin: number, gpioState: boolean) => {
      // Optimista UI frissítés: azonnal frissítjük a lokális állapotot,
      // nem várunk a szerver visszajelzésére
      setState((prev) => ({
        ...prev,
        gpioStates: { ...prev.gpioStates, [pin]: gpioState },
      }));
      sendMessage({ type: "gpio", pin, state: gpioState });
    },
    [sendMessage]
  );

  const sendMedia = useCallback(
    (video: boolean, audio: boolean, micMuted: boolean) => {
      sendMessage({ type: "media", video, audio, mic_muted: micMuted });
    },
    [sendMessage]
  );

  const clearAlerts = useCallback(() => {
    setState((prev) => ({ ...prev, alerts: [] }));
  }, []);

  return {
    state,
    sendDrive,
    sendCamera,
    sendGpio,
    sendMedia,
    clearAlerts,
  };
}
