"use client";

/**
 * RC Jármű vezérlő főoldal
 * - Teljes képernyős videó stream háttér
 * - Minden UI elem overlay-ként a videón (50% átlátszóság)
 * - Elrendezés:
 *   - Bal felső: GPIO gombok + üzenetpanel
 *   - Jobb felső: Média vezérlők
 *   - Bal alsó: Mozgás joystick
 *   - Jobb alsó: Kamera PTZ joystick
 *   - Alul középen: Telemetria
 */

import { useCallback, useState } from "react";
import { GpioButtons } from "@/components/GpioButtons";
import { Joystick } from "@/components/Joystick";
import { MediaControls } from "@/components/MediaControls";
import { MessagePanel } from "@/components/MessagePanel";
import { Telemetry } from "@/components/Telemetry";
import { VideoStream } from "@/components/VideoStream";
import { useVehicleWebSocket } from "@/hooks/useVehicleWebSocket";

// Szerver konfiguráció - módosítsd a Raspberry Pi IP-jére
const SERVER_HOST = process.env.NEXT_PUBLIC_SERVER_HOST ?? "192.168.1.100";
const SERVER_PORT = process.env.NEXT_PUBLIC_SERVER_PORT ?? "8000";
const WS_URL = `ws://${SERVER_HOST}:${SERVER_PORT}/ws`;
const HTTP_URL = `http://${SERVER_HOST}:${SERVER_PORT}`;

// GPIO pin konfiguráció (3 kapcsolható pin)
const GPIO_PINS = [
  { pin: 25, label: "GPIO1" },
  { pin: 8,  label: "GPIO2" },
  { pin: 7,  label: "GPIO3" },
];

// Tank kormányzás: joystick X/Y → bal/jobb motor sebesség
function joystickToTankDrive(x: number, y: number): { left: number; right: number } {
  // Y tengely: előre/hátra (negatív Y = előre a képernyőn)
  const throttle = -y;
  const steering = x;

  let left = throttle + steering;
  let right = throttle - steering;

  // Normalizálás -1.0 ... +1.0 közé
  const maxVal = Math.max(Math.abs(left), Math.abs(right), 1.0);
  left = left / maxVal;
  right = right / maxVal;

  return { left, right };
}

export default function VehicleControlPage() {
  const { state, sendDrive, sendCamera, sendGpio, sendMedia } =
    useVehicleWebSocket({
      url: WS_URL,
      reconnectInterval: 3000,
      maxAlerts: 3,
    });

  const [mediaState, setMediaState] = useState({
    videoEnabled: true,
    audioEnabled: true,
    micMuted: false,
  });

  // Mozgás joystick callback
  const handleDriveJoystick = useCallback(
    (x: number, y: number) => {
      const { left, right } = joystickToTankDrive(x, y);
      sendDrive(left, right);
    },
    [sendDrive]
  );

  // Kamera PTZ joystick callback
  const handleCameraJoystick = useCallback(
    (x: number, y: number) => {
      sendCamera(x, -y); // Y tengely invertálva: fel = pozitív tilt
    },
    [sendCamera]
  );

  // GPIO gomb callback
  const handleGpioToggle = useCallback(
    (pin: number, newState: boolean) => {
      sendGpio(pin, newState);
    },
    [sendGpio]
  );

  // Média vezérlő callback
  const handleMediaChange = useCallback(
    (newMediaState: typeof mediaState) => {
      setMediaState(newMediaState);
      sendMedia(
        newMediaState.videoEnabled,
        newMediaState.audioEnabled,
        newMediaState.micMuted
      );
    },
    [sendMedia]
  );

  return (
    <div
      className="relative w-screen h-screen overflow-hidden bg-black"
      style={{ touchAction: "none" }}
    >
      {/* ── HÁTTÉR: Teljes képernyős videó stream ── */}
      <VideoStream
        serverUrl={HTTP_URL}
        videoEnabled={mediaState.videoEnabled}
        audioEnabled={mediaState.audioEnabled}
        micMuted={mediaState.micMuted}
      />

      {/* ── OVERLAY: Minden UI elem a videón ── */}
      <div className="absolute inset-0 pointer-events-none">

        {/* ── BAL FELSŐ: GPIO gombok + kapcsolat jelző + üzenetpanel ── */}
        <div
          className="absolute top-3 left-3 flex flex-col gap-2 pointer-events-auto"
          style={{ zIndex: 10 }}
        >
          {/* Kapcsolat állapot + GPIO gombok */}
          <div className="flex flex-row items-center gap-2">
            {/* Kapcsolat jelző */}
            <div
              className="flex items-center gap-1.5 px-2 py-1 rounded-full"
              style={{
                background: "rgba(0,0,0,0.5)",
                border: `1px solid ${state.connected ? "rgba(34,197,94,0.6)" : "rgba(239,68,68,0.6)"}`,
              }}
            >
              <div
                className="w-2 h-2 rounded-full"
                style={{
                  background: state.connected ? "#22c55e" : "#ef4444",
                  boxShadow: state.connected
                    ? "0 0 6px #22c55e"
                    : "0 0 6px #ef4444",
                }}
              />
              <span className="text-white text-[10px] font-medium">
                {state.connected ? "Csatlakozva" : "Nincs kapcsolat"}
              </span>
            </div>

            {/* GPIO gombok */}
            <GpioButtons
              pins={GPIO_PINS}
              states={state.gpioStates}
              onToggle={handleGpioToggle}
            />
          </div>

          {/* Üzenetpanel (GPIO gombok alatt) */}
          <MessagePanel messages={state.alerts} />
        </div>

        {/* ── JOBB FELSŐ: Média vezérlők ── */}
        <div
          className="absolute top-3 right-3 pointer-events-auto"
          style={{ zIndex: 10 }}
        >
          <MediaControls state={mediaState} onChange={handleMediaChange} />
        </div>

        {/* ── ALUL KÖZÉPEN: Telemetria ── */}
        <div
          className="absolute bottom-4 left-1/2 -translate-x-1/2 pointer-events-none"
          style={{ zIndex: 10 }}
        >
          <Telemetry data={state.telemetry} />
        </div>

        {/* ── BAL ALSÓ: Mozgás joystick ── */}
        <div
          className="absolute bottom-6 left-6 pointer-events-auto"
          style={{ zIndex: 10 }}
        >
          <Joystick
            size={130}
            knobSize={46}
            onChange={handleDriveJoystick}
            smoothing={0.12}
            deadzone={0.05}
            label="Mozgás"
          />
        </div>

        {/* ── JOBB ALSÓ: Kamera PTZ joystick ── */}
        <div
          className="absolute bottom-6 right-6 pointer-events-auto"
          style={{ zIndex: 10 }}
        >
          <Joystick
            size={130}
            knobSize={46}
            onChange={handleCameraJoystick}
            smoothing={0.18}
            deadzone={0.04}
            label="Kamera"
          />
        </div>
      </div>
    </div>
  );
}
