"use client";

/**
 * Média vezérlő gombok komponens
 * - Videó stream be/ki
 * - Hang stream be/ki
 * - Kliens mikrofon némítás
 * - Jobb felső sarokban
 */

interface MediaState {
  videoEnabled: boolean;
  audioEnabled: boolean;
  micMuted: boolean;
}

interface MediaControlsProps {
  state: MediaState;
  onChange: (newState: MediaState) => void;
}

interface MediaButtonProps {
  active: boolean;
  activeColor: string;
  inactiveColor: string;
  label: string;
  icon: string;
  onClick: () => void;
  title: string;
}

function MediaButton({
  active,
  activeColor,
  inactiveColor,
  label,
  icon,
  onClick,
  title,
}: MediaButtonProps) {
  return (
    <button
      onClick={onClick}
      title={title}
      className="flex flex-col items-center justify-center rounded-full font-bold text-xs transition-all duration-200 active:scale-95 select-none"
      style={{
        width: 50,
        height: 50,
        background: active ? activeColor : inactiveColor,
        border: active
          ? "2px solid rgba(255,255,255,0.6)"
          : "2px solid rgba(148,163,184,0.4)",
        color: "white",
        backdropFilter: "blur(4px)",
        boxShadow: active
          ? "0 0 10px rgba(255,255,255,0.2)"
          : "0 2px 6px rgba(0,0,0,0.3)",
        textShadow: "0 1px 2px rgba(0,0,0,0.5)",
      }}
    >
      <span className="text-base leading-none">{icon}</span>
      <span className="text-[9px] mt-0.5 opacity-90">{label}</span>
    </button>
  );
}

export function MediaControls({ state, onChange }: MediaControlsProps) {
  const toggleVideo = () => {
    onChange({ ...state, videoEnabled: !state.videoEnabled });
  };

  const toggleAudio = () => {
    onChange({ ...state, audioEnabled: !state.audioEnabled });
  };

  const toggleMic = () => {
    onChange({ ...state, micMuted: !state.micMuted });
  };

  return (
    <div className="flex flex-row gap-2">
      <MediaButton
        active={state.videoEnabled}
        activeColor="rgba(59, 130, 246, 0.75)"
        inactiveColor="rgba(100, 116, 139, 0.6)"
        label="VID"
        icon={state.videoEnabled ? "📹" : "🚫"}
        onClick={toggleVideo}
        title={`Videó stream: ${state.videoEnabled ? "BE" : "KI"}`}
      />
      <MediaButton
        active={state.audioEnabled}
        activeColor="rgba(168, 85, 247, 0.75)"
        inactiveColor="rgba(100, 116, 139, 0.6)"
        label="HANG"
        icon={state.audioEnabled ? "🔊" : "🔇"}
        onClick={toggleAudio}
        title={`Hang stream: ${state.audioEnabled ? "BE" : "KI"}`}
      />
      <MediaButton
        active={!state.micMuted}
        activeColor="rgba(234, 179, 8, 0.75)"
        inactiveColor="rgba(239, 68, 68, 0.65)"
        label="MIC"
        icon={state.micMuted ? "🎤" : "🎙️"}
        onClick={toggleMic}
        title={`Mikrofon: ${state.micMuted ? "NÉMÍTVA" : "AKTÍV"}`}
      />
    </div>
  );
}
