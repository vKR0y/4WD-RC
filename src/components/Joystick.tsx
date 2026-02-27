"use client";

/**
 * Joystick komponens
 * - Kör alakú, minden irányban mozgó joystick
 * - Touch és egér támogatás
 * - Elengedéskor visszaáll középre
 * - Kliens oldali PID-szerű simítás (exponenciális simítás)
 */

import { useCallback, useEffect, useRef, useState } from "react";

interface JoystickProps {
  /** Joystick mérete (px) */
  size?: number;
  /** Belső gomb mérete (px) */
  knobSize?: number;
  /** Callback: x és y értékek -1.0 ... +1.0 között */
  onChange?: (x: number, y: number) => void;
  /** Simítási tényező (0-1, kisebb = simább) */
  smoothing?: number;
  /** Holt zóna (0-1) */
  deadzone?: number;
  /** Felirat */
  label?: string;
}

interface JoystickPosition {
  x: number;
  y: number;
}

export function Joystick({
  size = 120,
  knobSize = 44,
  onChange,
  smoothing = 0.15,
  deadzone = 0.05,
  label,
}: JoystickProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const animFrameRef = useRef<number | null>(null);
  const activePointerRef = useRef<number | null>(null);

  // Nyers (célpozíció) és simított pozíció
  const targetPosRef = useRef<JoystickPosition>({ x: 0, y: 0 });
  const smoothedPosRef = useRef<JoystickPosition>({ x: 0, y: 0 });
  const lastSentRef = useRef<JoystickPosition>({ x: 0, y: 0 });

  const [displayPos, setDisplayPos] = useState<JoystickPosition>({ x: 0, y: 0 });
  const [active, setActive] = useState(false);

  const radius = size / 2;
  const maxOffset = radius - knobSize / 2 - 4;

  const applyDeadzone = useCallback(
    (val: number): number => {
      if (Math.abs(val) < deadzone) return 0;
      // Lineáris skálázás a holt zónán kívül
      return (val - Math.sign(val) * deadzone) / (1 - deadzone);
    },
    [deadzone]
  );

  // Simítási animációs hurok
  const startSmoothingLoop = useCallback(() => {
    if (animFrameRef.current !== null) return;

    const loop = () => {
      const target = targetPosRef.current;
      const current = smoothedPosRef.current;

      // Exponenciális simítás
      const newX = current.x + (target.x - current.x) * smoothing;
      const newY = current.y + (target.y - current.y) * smoothing;

      smoothedPosRef.current = { x: newX, y: newY };
      setDisplayPos({ x: newX, y: newY });

      // Callback csak ha változott (küszöb: 0.01)
      const dx = Math.abs(newX - lastSentRef.current.x);
      const dy = Math.abs(newY - lastSentRef.current.y);
      if (dx > 0.01 || dy > 0.01) {
        const outX = applyDeadzone(newX);
        const outY = applyDeadzone(newY);
        onChange?.(outX, outY);
        lastSentRef.current = { x: newX, y: newY };
      }

      // Megállás ha közel van a célhoz és az aktív
      const distToTarget = Math.sqrt(
        (newX - target.x) ** 2 + (newY - target.y) ** 2
      );
      if (distToTarget < 0.001 && !active) {
        // Pontosan nullára állítás
        smoothedPosRef.current = { x: 0, y: 0 };
        setDisplayPos({ x: 0, y: 0 });
        onChange?.(0, 0);
        lastSentRef.current = { x: 0, y: 0 };
        animFrameRef.current = null;
        return;
      }

      animFrameRef.current = requestAnimationFrame(loop);
    };

    animFrameRef.current = requestAnimationFrame(loop);
  }, [smoothing, onChange, applyDeadzone, active]);

  const getPositionFromEvent = useCallback(
    (clientX: number, clientY: number): JoystickPosition => {
      if (!containerRef.current) return { x: 0, y: 0 };

      const rect = containerRef.current.getBoundingClientRect();
      const centerX = rect.left + rect.width / 2;
      const centerY = rect.top + rect.height / 2;

      let dx = clientX - centerX;
      let dy = clientY - centerY;

      // Kör határon belül tartás
      const dist = Math.sqrt(dx * dx + dy * dy);
      if (dist > maxOffset) {
        dx = (dx / dist) * maxOffset;
        dy = (dy / dist) * maxOffset;
      }

      // Normalizálás -1.0 ... +1.0
      return {
        x: dx / maxOffset,
        y: dy / maxOffset,
      };
    },
    [maxOffset]
  );

  const handlePointerDown = useCallback(
    (e: React.PointerEvent) => {
      e.preventDefault();
      if (activePointerRef.current !== null) return;
      activePointerRef.current = e.pointerId;
      containerRef.current?.setPointerCapture(e.pointerId);
      setActive(true);

      const pos = getPositionFromEvent(e.clientX, e.clientY);
      targetPosRef.current = pos;
      startSmoothingLoop();
    },
    [getPositionFromEvent, startSmoothingLoop]
  );

  const handlePointerMove = useCallback(
    (e: React.PointerEvent) => {
      if (e.pointerId !== activePointerRef.current) return;
      e.preventDefault();

      const pos = getPositionFromEvent(e.clientX, e.clientY);
      targetPosRef.current = pos;
    },
    [getPositionFromEvent]
  );

  const handlePointerUp = useCallback(
    (e: React.PointerEvent) => {
      if (e.pointerId !== activePointerRef.current) return;
      activePointerRef.current = null;
      setActive(false);

      // Visszaállás középre
      targetPosRef.current = { x: 0, y: 0 };
      startSmoothingLoop();
    },
    [startSmoothingLoop]
  );

  useEffect(() => {
    return () => {
      if (animFrameRef.current !== null) {
        cancelAnimationFrame(animFrameRef.current);
      }
    };
  }, []);

  // Gomb pozíció pixelben
  const knobX = displayPos.x * maxOffset;
  const knobY = displayPos.y * maxOffset;

  return (
    <div className="flex flex-col items-center gap-1 select-none">
      {label && (
        <span className="text-white text-xs font-medium opacity-80 drop-shadow">
          {label}
        </span>
      )}
      <div
        ref={containerRef}
        className="relative rounded-full cursor-pointer touch-none"
        style={{
          width: size,
          height: size,
          background: "rgba(255,255,255,0.15)",
          border: "2px solid rgba(255,255,255,0.4)",
          backdropFilter: "blur(4px)",
        }}
        onPointerDown={handlePointerDown}
        onPointerMove={handlePointerMove}
        onPointerUp={handlePointerUp}
        onPointerCancel={handlePointerUp}
      >
        {/* Kereszt jelzők */}
        <div
          className="absolute inset-0 flex items-center justify-center pointer-events-none"
          style={{ opacity: 0.3 }}
        >
          <div
            className="absolute bg-white"
            style={{ width: 1, height: "70%", top: "15%" }}
          />
          <div
            className="absolute bg-white"
            style={{ height: 1, width: "70%", left: "15%" }}
          />
        </div>

        {/* Joystick gomb */}
        <div
          className="absolute rounded-full pointer-events-none transition-shadow"
          style={{
            width: knobSize,
            height: knobSize,
            left: "50%",
            top: "50%",
            transform: `translate(calc(-50% + ${knobX}px), calc(-50% + ${knobY}px))`,
            background: active
              ? "rgba(99, 179, 237, 0.85)"
              : "rgba(255,255,255,0.7)",
            border: "2px solid rgba(255,255,255,0.9)",
            boxShadow: active
              ? "0 0 12px rgba(99,179,237,0.8)"
              : "0 2px 8px rgba(0,0,0,0.3)",
          }}
        />
      </div>
    </div>
  );
}
