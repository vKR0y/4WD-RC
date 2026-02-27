"use client";

/**
 * Videó stream komponens
 * - WebRTC alapú Pi Camera stream
 * - Teljes képernyős megjelenítés (object-fit: cover)
 * - Kapcsolat állapot jelzés
 */

import { useCallback, useEffect, useRef, useState } from "react";

interface VideoStreamProps {
  serverUrl: string;
  videoEnabled: boolean;
  audioEnabled: boolean;
  micMuted: boolean;
}

type StreamState = "disconnected" | "connecting" | "connected" | "error";

export function VideoStream({
  serverUrl,
  videoEnabled,
  audioEnabled,
  micMuted,
}: VideoStreamProps) {
  const videoRef = useRef<HTMLVideoElement>(null);
  const pcRef = useRef<RTCPeerConnection | null>(null);
  const localStreamRef = useRef<MediaStream | null>(null);
  const [streamState, setStreamState] = useState<StreamState>("disconnected");

  const cleanup = useCallback(() => {
    if (localStreamRef.current) {
      localStreamRef.current.getTracks().forEach((t) => t.stop());
      localStreamRef.current = null;
    }
    if (pcRef.current) {
      pcRef.current.close();
      pcRef.current = null;
    }
    if (videoRef.current) {
      videoRef.current.srcObject = null;
    }
  }, []);

  const connect = useCallback(async () => {
    if (!videoEnabled) return;

    cleanup();
    setStreamState("connecting");

    try {
      const pc = new RTCPeerConnection({
        iceServers: [{ urls: "stun:stun.l.google.com:19302" }],
      });
      pcRef.current = pc;

      // Kliens mikrofon hozzáadása (ha nem némított)
      if (audioEnabled) {
        try {
          const localStream = await navigator.mediaDevices.getUserMedia({
            audio: !micMuted,
            video: false,
          });
          localStreamRef.current = localStream;
          localStream.getTracks().forEach((track) => {
            pc.addTrack(track, localStream);
          });
        } catch (e) {
          console.warn("Mikrofon nem elérhető:", e);
        }
      }

      // Szerver stream fogadása
      pc.ontrack = (event) => {
        if (videoRef.current && event.streams[0]) {
          videoRef.current.srcObject = event.streams[0];
          setStreamState("connected");
        }
      };

      pc.onconnectionstatechange = () => {
        const state = pc.connectionState;
        if (state === "connected") {
          setStreamState("connected");
        } else if (state === "failed" || state === "closed") {
          setStreamState("error");
        }
      };

      // Transceiver hozzáadása (szerver stream fogadáshoz)
      pc.addTransceiver("video", { direction: "recvonly" });
      if (audioEnabled) {
        pc.addTransceiver("audio", { direction: "sendrecv" });
      }

      // SDP offer létrehozása
      const offer = await pc.createOffer();
      await pc.setLocalDescription(offer);

      // ICE gathering befejezésének megvárása
      await new Promise<void>((resolve) => {
        if (pc.iceGatheringState === "complete") {
          resolve();
          return;
        }
        const checkState = () => {
          if (pc.iceGatheringState === "complete") {
            pc.removeEventListener("icegatheringstatechange", checkState);
            resolve();
          }
        };
        pc.addEventListener("icegatheringstatechange", checkState);
        // Timeout: max 3 másodperc
        setTimeout(resolve, 3000);
      });

      // Offer küldése a szervernek
      const offerUrl = `${serverUrl}/offer`;
      const response = await fetch(offerUrl, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          sdp: pc.localDescription?.sdp,
          type: pc.localDescription?.type,
          video: videoEnabled,
          audio: audioEnabled,
        }),
      });

      if (!response.ok) {
        throw new Error(`Szerver hiba: ${response.status}`);
      }

      const answer = await response.json();
      await pc.setRemoteDescription(
        new RTCSessionDescription({ sdp: answer.sdp, type: answer.type })
      );

    } catch (e) {
      console.error("WebRTC kapcsolódási hiba:", e);
      setStreamState("error");
    }
  }, [serverUrl, videoEnabled, audioEnabled, micMuted, cleanup]);

  // Mikrofon némítás frissítése
  useEffect(() => {
    if (localStreamRef.current) {
      localStreamRef.current.getAudioTracks().forEach((track) => {
        track.enabled = !micMuted;
      });
    }
  }, [micMuted]);

  // Kapcsolat kezelés
  useEffect(() => {
    if (videoEnabled) {
      connect();
    } else {
      cleanup();
      setStreamState("disconnected");
    }

    return cleanup;
  }, [videoEnabled, audioEnabled, connect, cleanup]);

  const stateLabel: Record<StreamState, string> = {
    disconnected: "Videó kikapcsolva",
    connecting: "Csatlakozás...",
    connected: "",
    error: "Kapcsolati hiba - újracsatlakozás...",
  };

  return (
    <div className="absolute inset-0 bg-black">
      {/* Videó elem - teljes képernyős */}
      <video
        ref={videoRef}
        autoPlay
        playsInline
        muted={!audioEnabled}
        className="w-full h-full"
        style={{ objectFit: "cover" }}
      />

      {/* Állapot jelzés ha nincs stream */}
      {streamState !== "connected" && (
        <div className="absolute inset-0 flex items-center justify-center">
          <div
            className="flex flex-col items-center gap-3 px-6 py-4 rounded-xl"
            style={{ background: "rgba(0,0,0,0.6)" }}
          >
            {streamState === "connecting" && (
              <div
                className="w-8 h-8 rounded-full border-2 border-white border-t-transparent animate-spin"
              />
            )}
            {streamState === "error" && (
              <span className="text-red-400 text-2xl">⚠️</span>
            )}
            {streamState === "disconnected" && (
              <span className="text-gray-400 text-2xl">📷</span>
            )}
            <span className="text-white text-sm opacity-80">
              {stateLabel[streamState]}
            </span>
          </div>
        </div>
      )}
    </div>
  );
}
