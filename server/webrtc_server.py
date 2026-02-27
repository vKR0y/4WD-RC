"""
WebRTC szerver modul
- Pi Camera videó stream (aiortc)
- Mikrofon audio stream
- Hangszóró audio fogadás
- FastAPI WebRTC signaling endpoint
"""

import asyncio
import json
import logging
from typing import Optional

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

try:
    from aiortc import RTCPeerConnection, RTCSessionDescription, VideoStreamTrack, AudioStreamTrack
    from aiortc.contrib.media import MediaPlayer, MediaRelay
    AIORTC_AVAILABLE = True
except ImportError:
    AIORTC_AVAILABLE = False

try:
    import av
    AV_AVAILABLE = True
except ImportError:
    AV_AVAILABLE = False

logger = logging.getLogger(__name__)

router = APIRouter()

# Aktív peer kapcsolatok
peer_connections = set()
media_relay: Optional[object] = None
camera_player: Optional[object] = None


class SimulatedVideoTrack:
    """Szimulált videó track (ha nincs kamera)."""
    kind = "video"

    async def recv(self):
        """Fekete képkocka visszaadása."""
        import fractions
        try:
            import av as av_lib
            frame = av_lib.VideoFrame(width=640, height=480, format="yuv420p")
            for plane in frame.planes:
                plane.update(bytes(plane.buffer_size))
            frame.pts = 0
            frame.time_base = fractions.Fraction(1, 30)
            return frame
        except Exception:
            await asyncio.sleep(1/30)
            return None


def create_camera_track():
    """Pi Camera track létrehozása."""
    if not AIORTC_AVAILABLE or not AV_AVAILABLE:
        logger.warning("aiortc/av nem elérhető, szimulált videó track")
        return None

    try:
        # Pi Camera V4L2 eszköz
        player = MediaPlayer(
            "/dev/video0",
            format="v4l2",
            options={
                "video_size": "640x480",
                "framerate": "30",
            }
        )
        return player
    except Exception as e:
        logger.warning(f"Pi Camera nem elérhető: {e}")
        try:
            # Fallback: teszt videó
            player = MediaPlayer(
                "testsrc=size=640x480:rate=30",
                format="lavfi"
            )
            return player
        except Exception as e2:
            logger.error(f"Teszt videó sem elérhető: {e2}")
            return None


def create_mic_track():
    """Mikrofon audio track létrehozása."""
    if not AIORTC_AVAILABLE:
        return None

    try:
        player = MediaPlayer(
            "default",
            format="alsa",
            options={"channels": "1", "sample_rate": "48000"}
        )
        return player
    except Exception as e:
        logger.warning(f"Mikrofon nem elérhető: {e}")
        try:
            # Fallback: teszt hang
            player = MediaPlayer(
                "sine=frequency=440:sample_rate=48000",
                format="lavfi"
            )
            return player
        except Exception:
            return None


@router.post("/offer")
async def webrtc_offer(request: Request):
    """
    WebRTC offer feldolgozása.
    Kliens SDP offer → szerver SDP answer.
    """
    if not AIORTC_AVAILABLE:
        return JSONResponse(
            {"error": "WebRTC nem elérhető a szerveren"},
            status_code=503
        )

    try:
        params = await request.json()
        offer = RTCSessionDescription(sdp=params["sdp"], type=params["type"])

        pc = RTCPeerConnection()
        peer_connections.add(pc)

        @pc.on("connectionstatechange")
        async def on_connectionstatechange():
            logger.info(f"WebRTC kapcsolat állapot: {pc.connectionState}")
            if pc.connectionState in ("failed", "closed"):
                await pc.close()
                peer_connections.discard(pc)

        @pc.on("track")
        def on_track(track):
            """Kliens audio track fogadása (hangszóró)."""
            logger.info(f"Track fogadva: {track.kind}")
            if track.kind == "audio":
                # TODO: hangszóró lejátszás implementálása
                pass

        # Videó track hozzáadása
        video_enabled = params.get("video", True)
        audio_enabled = params.get("audio", True)

        if video_enabled:
            camera = create_camera_track()
            if camera and hasattr(camera, 'video') and camera.video:
                pc.addTrack(camera.video)
                logger.info("Kamera videó track hozzáadva")
            else:
                logger.warning("Kamera nem elérhető, videó track kihagyva")

        if audio_enabled:
            mic = create_mic_track()
            if mic and hasattr(mic, 'audio') and mic.audio:
                pc.addTrack(mic.audio)
                logger.info("Mikrofon audio track hozzáadva")

        # SDP answer generálás
        await pc.setRemoteDescription(offer)
        answer = await pc.createAnswer()
        await pc.setLocalDescription(answer)

        return JSONResponse({
            "sdp": pc.localDescription.sdp,
            "type": pc.localDescription.type
        })

    except Exception as e:
        logger.error(f"WebRTC offer hiba: {e}")
        return JSONResponse({"error": str(e)}, status_code=500)


@router.post("/ice-candidate")
async def ice_candidate(request: Request):
    """ICE candidate feldolgozása."""
    try:
        params = await request.json()
        # ICE candidate kezelés (ha szükséges)
        return JSONResponse({"status": "ok"})
    except Exception as e:
        logger.error(f"ICE candidate hiba: {e}")
        return JSONResponse({"error": str(e)}, status_code=500)


async def cleanup_connections():
    """Minden WebRTC kapcsolat lezárása."""
    for pc in list(peer_connections):
        await pc.close()
    peer_connections.clear()
    logger.info("WebRTC kapcsolatok lezárva")
