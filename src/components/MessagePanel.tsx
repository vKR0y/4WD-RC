"use client";

/**
 * Üzenetpanel komponens
 * - Szerver üzenetek megjelenítése (max 3, időbélyeggel)
 * - Összecsukható: bal oldali nyíl gombbal
 * - Ha nincs üzenet: nem látható
 * - Háttér: világosszürke, 50% átlátszóság
 * - Max méret: ablak 1/4-e (szélesség és magasság)
 * - Vertikálisan görgethető ha sok üzenet
 */

import { useEffect, useRef, useState } from "react";
import type { AlertMessage } from "@/hooks/useVehicleWebSocket";

interface MessagePanelProps {
  messages: AlertMessage[];
}

function formatTime(isoString: string): string {
  try {
    const date = new Date(isoString);
    return date.toLocaleTimeString("hu-HU", {
      hour: "2-digit",
      minute: "2-digit",
      second: "2-digit",
    });
  } catch {
    return "";
  }
}

export function MessagePanel({ messages }: MessagePanelProps) {
  const [collapsed, setCollapsed] = useState(false);
  const scrollRef = useRef<HTMLDivElement>(null);

  // Automatikus görgetés az utolsó üzenethez
  useEffect(() => {
    if (scrollRef.current && !collapsed) {
      scrollRef.current.scrollTop = 0; // Legújabb felül
    }
  }, [messages, collapsed]);

  // Ha nincs üzenet, ne jelenjen meg
  if (messages.length === 0) {
    return null;
  }

  return (
    <div className="flex flex-row items-stretch" style={{ maxWidth: "25vw" }}>
      {/* Összecsukott állapot: csak a kinyitó nyíl látszik */}
      {collapsed ? (
        <button
          onClick={() => setCollapsed(false)}
          title="Üzenetek megjelenítése"
          className="flex items-center justify-center rounded-r-lg transition-all duration-200 hover:opacity-90 active:scale-95"
          style={{
            width: 45,
            background: "rgba(200, 200, 200, 0.5)",
            border: "1px solid rgba(255,255,255,0.3)",
            backdropFilter: "blur(8px)",
            color: "white",
            fontSize: 20,
          }}
          aria-label="Üzenetek megjelenítése"
        >
          ›
        </button>
      ) : (
        <>
          {/* Összecsukó nyíl - bal oldal, teljes magasság */}
          <button
            onClick={() => setCollapsed(true)}
            title="Üzenetek elrejtése"
            className="flex items-center justify-center flex-shrink-0 rounded-l-lg transition-all duration-200 hover:opacity-90 active:scale-95"
            style={{
              width: 45,
              background: "rgba(200, 200, 200, 0.5)",
              border: "1px solid rgba(255,255,255,0.3)",
              borderRight: "none",
              backdropFilter: "blur(8px)",
              color: "white",
              fontSize: 20,
            }}
            aria-label="Üzenetek elrejtése"
          >
            ‹
          </button>

          {/* Üzenet tartalom */}
          <div
            className="flex flex-col rounded-r-lg overflow-hidden"
            style={{
              background: "rgba(200, 200, 200, 0.5)",
              border: "1px solid rgba(255,255,255,0.3)",
              borderLeft: "none",
              backdropFilter: "blur(8px)",
              maxWidth: "calc(25vw - 45px)",
              maxHeight: "25vh",
            }}
          >
            <div
              ref={scrollRef}
              className="overflow-y-auto flex flex-col gap-1 p-2"
              style={{ maxHeight: "25vh" }}
            >
              {messages.map((msg, idx) => (
                <div
                  key={idx}
                  className="flex flex-col gap-0.5 rounded-md px-2 py-1"
                  style={{
                    background:
                      idx === 0
                        ? "rgba(255,255,255,0.25)"
                        : "rgba(255,255,255,0.1)",
                    borderLeft: "3px solid rgba(255,255,255,0.5)",
                  }}
                >
                  <span
                    className="text-white font-medium leading-snug"
                    style={{ fontSize: 12 }}
                  >
                    {msg.message}
                  </span>
                  <span
                    className="text-white opacity-60"
                    style={{ fontSize: 10 }}
                  >
                    {formatTime(msg.ts)}
                  </span>
                </div>
              ))}
            </div>
          </div>
        </>
      )}
    </div>
  );
}
