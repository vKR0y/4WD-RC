"use client";

/**
 * GPIO nyomógombok komponens
 * - 3 db 50px-es gomb a bal felső sarokban
 * - Be/ki kapcsolás, szín jelzi az állapotot
 * - Zöld = BE, szürke = KI
 */

interface GpioButtonsProps {
  /** GPIO pin számok és nevek */
  pins: Array<{ pin: number; label: string }>;
  /** GPIO állapotok (pin → boolean) */
  states: Record<number, boolean>;
  /** Gomb kattintás callback */
  onToggle: (pin: number, newState: boolean) => void;
}

export function GpioButtons({ pins, states, onToggle }: GpioButtonsProps) {
  return (
    <div className="flex flex-row gap-2">
      {pins.map(({ pin, label }) => {
        const isOn = states[pin] ?? false;
        return (
          <button
            key={pin}
            onClick={() => onToggle(pin, !isOn)}
            title={`GPIO${pin}: ${isOn ? "BE" : "KI"}`}
            className="flex flex-col items-center justify-center rounded-full font-bold text-xs transition-all duration-200 active:scale-95 select-none"
            style={{
              width: 50,
              height: 50,
              background: isOn
                ? "rgba(34, 197, 94, 0.75)"   // zöld - BE
                : "rgba(100, 116, 139, 0.6)",  // szürke - KI
              border: isOn
                ? "2px solid rgba(74, 222, 128, 0.9)"
                : "2px solid rgba(148, 163, 184, 0.5)",
              color: "white",
              backdropFilter: "blur(4px)",
              boxShadow: isOn
                ? "0 0 10px rgba(34,197,94,0.5)"
                : "0 2px 6px rgba(0,0,0,0.3)",
              textShadow: "0 1px 2px rgba(0,0,0,0.5)",
            }}
          >
            <span className="text-[10px] leading-tight">{label}</span>
            <span className="text-[9px] opacity-80">{isOn ? "BE" : "KI"}</span>
          </button>
        );
      })}
    </div>
  );
}
