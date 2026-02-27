"""
Távirányítású jármű - FastAPI WebSocket szerver
Raspberry Pi / Proxmox Python backend
"""

import asyncio
import json
import logging
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Set

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

from motor_controller import MotorController
from encoder_monitor import EncoderMonitor
from camera_ptz import CameraPTZ
from voltage_monitor import VoltageMonitor
from gpio_manager import GPIOManager

# Logging konfiguráció
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s"
)
logger = logging.getLogger(__name__)

# Globális komponensek
motor_ctrl: MotorController = None
encoder_mon: EncoderMonitor = None
camera_ptz: CameraPTZ = None
voltage_mon: VoltageMonitor = None
gpio_mgr: GPIOManager = None

# Aktív WebSocket kapcsolatok
active_connections: Set[WebSocket] = set()


async def broadcast(message: dict):
    """Üzenet küldése minden csatlakozott kliensnek."""
    if not active_connections:
        return
    data = json.dumps(message)
    disconnected = set()
    for ws in active_connections:
        try:
            await ws.send_text(data)
        except Exception:
            disconnected.add(ws)
    active_connections -= disconnected


async def send_alert(message: str):
    """Hibaüzenet / értesítés küldése a klienseknek."""
    await broadcast({
        "type": "alert",
        "message": message,
        "ts": datetime.now().isoformat()
    })


async def telemetry_loop():
    """Telemetria adatok periodikus küldése (10 Hz)."""
    while True:
        try:
            left_rpm = encoder_mon.get_left_rpm() if encoder_mon else 0
            right_rpm = encoder_mon.get_right_rpm() if encoder_mon else 0
            voltage = voltage_mon.get_voltage() if voltage_mon else 0.0
            battery_pct = voltage_mon.get_battery_percent() if voltage_mon else 0

            await broadcast({
                "type": "telemetry",
                "left_rpm": round(left_rpm, 1),
                "right_rpm": round(right_rpm, 1),
                "voltage": round(voltage, 2),
                "battery_pct": round(battery_pct, 1)
            })

            # Alacsony töltöttség figyelmeztetés
            if voltage_mon and voltage_mon.is_low_battery():
                await send_alert(f"⚠️ Alacsony akkumulátor töltöttség: {battery_pct:.0f}% ({voltage:.2f}V)")

        except Exception as e:
            logger.error(f"Telemetria hiba: {e}")

        await asyncio.sleep(0.1)  # 10 Hz


async def encoder_alert_loop():
    """Enkóder alapú kerék megállás figyelés."""
    while True:
        try:
            if encoder_mon and motor_ctrl:
                stalled = encoder_mon.check_stall(motor_ctrl.get_setpoints())
                for wheel, is_stalled in stalled.items():
                    if is_stalled:
                        await send_alert(f"⚠️ Kerék megállt: {wheel}")
        except Exception as e:
            logger.error(f"Enkóder alert hiba: {e}")
        await asyncio.sleep(0.2)  # 5 Hz


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Alkalmazás életciklus kezelés."""
    global motor_ctrl, encoder_mon, camera_ptz, voltage_mon, gpio_mgr

    logger.info("Szerver inicializálás...")

    try:
        motor_ctrl = MotorController()
        motor_ctrl.start()
        logger.info("Motor vezérlő elindítva")
    except Exception as e:
        logger.warning(f"Motor vezérlő nem elérhető (szimuláció mód): {e}")
        motor_ctrl = MotorController(simulation=True)
        motor_ctrl.start()

    try:
        encoder_mon = EncoderMonitor()
        encoder_mon.start()
        logger.info("Enkóder figyelő elindítva")
    except Exception as e:
        logger.warning(f"Enkóder figyelő nem elérhető (szimuláció mód): {e}")
        encoder_mon = EncoderMonitor(simulation=True)
        encoder_mon.start()

    try:
        camera_ptz = CameraPTZ()
        camera_ptz.start()
        logger.info("Kamera PTZ elindítva")
    except Exception as e:
        logger.warning(f"Kamera PTZ nem elérhető: {e}")
        camera_ptz = CameraPTZ(simulation=True)

    try:
        voltage_mon = VoltageMonitor()
        logger.info("Feszültség mérő elindítva")
    except Exception as e:
        logger.warning(f"Feszültség mérő nem elérhető (szimuláció mód): {e}")
        voltage_mon = VoltageMonitor(simulation=True)

    try:
        gpio_mgr = GPIOManager()
        logger.info("GPIO manager elindítva")
    except Exception as e:
        logger.warning(f"GPIO manager nem elérhető (szimuláció mód): {e}")
        gpio_mgr = GPIOManager(simulation=True)

    # Háttér feladatok indítása
    telemetry_task = asyncio.create_task(telemetry_loop())
    encoder_task = asyncio.create_task(encoder_alert_loop())

    logger.info("Szerver készen áll")
    yield

    # Leállítás
    logger.info("Szerver leállítás...")
    telemetry_task.cancel()
    encoder_task.cancel()

    if motor_ctrl:
        motor_ctrl.stop_all()
        motor_ctrl.cleanup()
    if encoder_mon:
        encoder_mon.cleanup()
    if camera_ptz:
        camera_ptz.cleanup()
    if gpio_mgr:
        gpio_mgr.cleanup()

    logger.info("Szerver leállítva")


app = FastAPI(
    title="RC Jármű Szerver",
    description="Távirányítású jármű vezérlő szerver",
    version="1.0.0",
    lifespan=lifespan
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
async def health_check():
    """Szerver állapot ellenőrzés."""
    return {
        "status": "ok",
        "timestamp": datetime.now().isoformat(),
        "components": {
            "motor": motor_ctrl is not None,
            "encoder": encoder_mon is not None,
            "camera": camera_ptz is not None,
            "voltage": voltage_mon is not None,
            "gpio": gpio_mgr is not None,
        }
    }


@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    """Fő WebSocket végpont a kliens kommunikációhoz."""
    await websocket.accept()
    active_connections.add(websocket)
    client_host = websocket.client.host if websocket.client else "ismeretlen"
    logger.info(f"Kliens csatlakozott: {client_host}")

    # Kezdeti GPIO állapot küldése
    if gpio_mgr:
        states = gpio_mgr.get_all_states()
        for pin, state in states.items():
            await websocket.send_text(json.dumps({
                "type": "gpio_state",
                "pin": pin,
                "state": state
            }))

    try:
        while True:
            data = await websocket.receive_text()
            try:
                msg = json.loads(data)
                await handle_message(msg, websocket)
            except json.JSONDecodeError:
                logger.warning(f"Érvénytelen JSON: {data}")
            except Exception as e:
                logger.error(f"Üzenet feldolgozási hiba: {e}")

    except WebSocketDisconnect:
        logger.info(f"Kliens lecsatlakozott: {client_host}")
    finally:
        active_connections.discard(websocket)
        # Ha nincs több kliens, állítsuk le a motorokat
        if not active_connections and motor_ctrl:
            motor_ctrl.stop_all()
            logger.info("Nincs aktív kliens - motorok leállítva")


async def handle_message(msg: dict, websocket: WebSocket):
    """Bejövő WebSocket üzenet feldolgozása."""
    msg_type = msg.get("type")

    if msg_type == "drive":
        # Mozgás vezérlés: left és right -1.0 és 1.0 között
        left = float(msg.get("left", 0.0))
        right = float(msg.get("right", 0.0))
        left = max(-1.0, min(1.0, left))
        right = max(-1.0, min(1.0, right))
        if motor_ctrl:
            motor_ctrl.set_speed(left, right)

    elif msg_type == "camera":
        # Kamera PTZ vezérlés
        pan = float(msg.get("pan", 0.0))
        tilt = float(msg.get("tilt", 0.0))
        pan = max(-1.0, min(1.0, pan))
        tilt = max(-1.0, min(1.0, tilt))
        if camera_ptz:
            camera_ptz.move(pan, tilt)

    elif msg_type == "gpio":
        # GPIO ki/be kapcsolás
        pin = int(msg.get("pin", 0))
        state = bool(msg.get("state", False))
        if gpio_mgr:
            new_state = gpio_mgr.set_pin(pin, state)
            # Visszajelzés küldése
            await broadcast({
                "type": "gpio_state",
                "pin": pin,
                "state": new_state
            })

    elif msg_type == "media":
        # Média vezérlés (videó/hang stream kapcsolás)
        video_enabled = bool(msg.get("video", True))
        audio_enabled = bool(msg.get("audio", True))
        mic_muted = bool(msg.get("mic_muted", False))
        if camera_ptz:
            camera_ptz.set_video_enabled(video_enabled)
        logger.info(f"Média állapot: videó={video_enabled}, hang={audio_enabled}, mic_némítva={mic_muted}")

    else:
        logger.warning(f"Ismeretlen üzenet típus: {msg_type}")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=8000,
        reload=False,
        log_level="info"
    )
