"use client";

/**
 * Telemetria kijelző komponens
 * - Bal és jobb oldali kerekek sebessége (RPM + sávjelző)
 * - Akkumulátor töltöttség (feszültség + százalék)
 * - Alul középen elhelyezve
 */

import type { TelemetryData } from "@/hooks/useVehicleWebSocket";

interface TelemetryProps {
  data: TelemetryData;
  maxRpm?: number;
}

const MAX_RPM = 3350;

function SpeedBar({
  rpm,
  maxRpm,
  label,
  color,
}: {
  rpm: number;
  maxRpm: number;
  label: string;
  color: string;
}) {
  const pct = Math.min(100, Math.max(0, (rpm / maxRpm) * 100));

  return (
    <div className="flex flex-col items-center gap-0.5" style={{ minWidth: 70 }}>
      <span className="text-white text-[10px] font-medium opacity-80">{label}</span>
      <div
        className="w-full rounded-full overflow-hidden"
        style={{
          height: 8,
          background: "rgba(255,255,255,0.15)",
          border: "1px solid rgba(255,255,255,0.2)",
        }}
      >
        <div
          className="h-full rounded-full transition-all duration-100"
          style={{
            width: `${pct}%`,
            background: color,
          }}
        />
      </div>
      <span className="text-white text-[11px] font-bold">
        {Math.round(rpm)} <span className="text-[9px] opacity-70">RPM</span>
      </span>
    </div>
  );
}

function BatteryIndicator({
  voltage,
  pct,
}: {
  voltage: number;
  pct: number;
}) {
  const isLow = pct < 20;
  const isMedium = pct < 50;

  const color = isLow
    ? "rgba(239, 68, 68, 0.9)"
    : isMedium
    ? "rgba(234, 179, 8, 0.9)"
    : "rgba(34, 197, 94, 0.9)";

  return (
    <div className="flex flex-col items-center gap-0.5" style={{ minWidth: 80 }}>
      <span className="text-white text-[10px] font-medium opacity-80">Akkumulátor</span>
      <div className="flex items-center gap-1">
        {/* Akkumulátor ikon */}
        <div
          className="relative flex items-center"
          style={{ width: 28, height: 14 }}
        >
          <div
            className="rounded-sm overflow-hidden"
            style={{
              width: 24,
              height: 14,
              border: "1.5px solid rgba(255,255,255,0.6)",
              background: "rgba(0,0,0,0.3)",
            }}
          >
            <div
              className="h-full transition-all duration-300"
              style={{
                width: `${pct}%`,
                background: color,
              }}
            />
          </div>
          {/* Akkumulátor pólus */}
          <div
            className="absolute rounded-r-sm"
            style={{
              right: -3,
              top: "25%",
              width: 3,
              height: "50%",
              background: "rgba(255,255,255,0.6)",
            }}
          />
        </div>
        <span
          className="text-[11px] font-bold"
          style={{ color: isLow ? "rgb(252,165,165)" : "white" }}
        >
          {Math.round(pct)}%
        </span>
      </div>
      <span className="text-white text-[10px] opacity-70">
        {voltage.toFixed(1)}V
      </span>
    </div>
  );
}

export function Telemetry({ data, maxRpm = MAX_RPM }: TelemetryProps) {
  return (
    <div
      className="flex flex-row items-center gap-4 px-4 py-2 rounded-xl"
      style={{
        background: "rgba(0,0,0,0.5)",
        border: "1px solid rgba(255,255,255,0.15)",
        backdropFilter: "blur(8px)",
      }}
    >
      <SpeedBar
        rpm={data.left_rpm}
        maxRpm={maxRpm}
        label="Bal kerék"
        color="rgba(99, 179, 237, 0.9)"
      />
      <div
        className="w-px self-stretch"
        style={{ background: "rgba(255,255,255,0.2)" }}
      />
      <BatteryIndicator voltage={data.voltage} pct={data.battery_pct} />
      <div
        className="w-px self-stretch"
        style={{ background: "rgba(255,255,255,0.2)" }}
      />
      <SpeedBar
        rpm={data.right_rpm}
        maxRpm={maxRpm}
        label="Jobb kerék"
        color="rgba(167, 139, 250, 0.9)"
      />
    </div>
  );
}
