"""
Kamera PTZ (Pan-Tilt-Zoom) vezérlő modul
- Pan és Tilt szervómotorok pigpio PWM vezérlése
- Videó stream engedélyezés/tiltás
"""

import logging
import threading
import time

try:
    import pigpio
    PIGPIO_AVAILABLE = True
except ImportError:
    PIGPIO_AVAILABLE = False

logger = logging.getLogger(__name__)

# Szervó GPIO pin kiosztás
PAN_PIN = 23    # Pan (vízszintes) szervó
TILT_PIN = 24   # Tilt (függőleges) szervó

# Szervó PWM értékek (pigpio: mikroszekundum, 500-2500)
SERVO_MIN_PW = 500    # Bal / Le végállás
SERVO_MID_PW = 1500   # Középállás
SERVO_MAX_PW = 2500   # Jobb / Fel végállás

# Mozgás sebesség (mikroszekundum/lépés)
SERVO_STEP = 20
SERVO_UPDATE_INTERVAL = 0.02  # 50 Hz


class CameraPTZ:
    """
    Kamera Pan-Tilt vezérlő.
    Joystick értékek (-1.0 ... +1.0) alapján mozgatja a szervókat.
    """

    def __init__(self, simulation: bool = False):
        self.simulation = simulation or not PIGPIO_AVAILABLE
        self._lock = threading.Lock()

        # Aktuális szervó pozíciók (mikroszekundum)
        self._pan_pw = SERVO_MID_PW
        self._tilt_pw = SERVO_MID_PW

        # Célpozíciók
        self._pan_target = SERVO_MID_PW
        self._tilt_target = SERVO_MID_PW

        # Videó stream állapot
        self._video_enabled = True

        # pigpio kapcsolat
        self._pi = None
        self._running = False
        self._servo_thread = None

        if not self.simulation:
            try:
                self._pi = pigpio.pi()
                if not self._pi.connected:
                    raise RuntimeError("pigpio démon nem fut")
            except Exception as e:
                logger.error(f"pigpio kapcsolat hiba: {e}")
                self.simulation = True

        if self.simulation:
            logger.info("Kamera PTZ SZIMULÁCIÓ módban fut")

    def start(self):
        """PTZ vezérlő indítása."""
        if not self.simulation and self._pi:
            self._pi.set_mode(PAN_PIN, pigpio.OUTPUT)
            self._pi.set_mode(TILT_PIN, pigpio.OUTPUT)
            # Középállásba
            self._pi.set_servo_pulsewidth(PAN_PIN, SERVO_MID_PW)
            self._pi.set_servo_pulsewidth(TILT_PIN, SERVO_MID_PW)

        self._running = True
        self._servo_thread = threading.Thread(
            target=self._servo_loop,
            daemon=True,
            name="CameraPTZLoop"
        )
        self._servo_thread.start()
        logger.info("Kamera PTZ elindítva")

    def move(self, pan: float, tilt: float):
        """
        Kamera mozgatása.
        pan:  -1.0 (bal) ... +1.0 (jobb)
        tilt: -1.0 (le)  ... +1.0 (fel)
        """
        pan = max(-1.0, min(1.0, pan))
        tilt = max(-1.0, min(1.0, tilt))

        # Joystick értéket PWM értékre konvertálás
        pan_pw = int(SERVO_MID_PW + pan * (SERVO_MAX_PW - SERVO_MID_PW))
        tilt_pw = int(SERVO_MID_PW + tilt * (SERVO_MAX_PW - SERVO_MID_PW))

        pan_pw = max(SERVO_MIN_PW, min(SERVO_MAX_PW, pan_pw))
        tilt_pw = max(SERVO_MIN_PW, min(SERVO_MAX_PW, tilt_pw))

        with self._lock:
            self._pan_target = pan_pw
            self._tilt_target = tilt_pw

        if self.simulation:
            logger.debug(f"[SIM] Kamera PTZ: pan={pan:.2f} ({pan_pw}µs), tilt={tilt:.2f} ({tilt_pw}µs)")

    def center(self):
        """Kamera visszaállítása középállásba."""
        with self._lock:
            self._pan_target = SERVO_MID_PW
            self._tilt_target = SERVO_MID_PW

    def _servo_loop(self):
        """Szervó pozíció frissítő hurok (50 Hz)."""
        while self._running:
            try:
                with self._lock:
                    pan_target = self._pan_target
                    tilt_target = self._tilt_target

                # Fokozatos mozgás a célpozíció felé
                pan_new = self._move_toward(self._pan_pw, pan_target, SERVO_STEP)
                tilt_new = self._move_toward(self._tilt_pw, tilt_target, SERVO_STEP)

                if pan_new != self._pan_pw or tilt_new != self._tilt_pw:
                    self._pan_pw = pan_new
                    self._tilt_pw = tilt_new

                    if not self.simulation and self._pi:
                        self._pi.set_servo_pulsewidth(PAN_PIN, self._pan_pw)
                        self._pi.set_servo_pulsewidth(TILT_PIN, self._tilt_pw)

            except Exception as e:
                logger.error(f"Szervó vezérlő hiba: {e}")

            time.sleep(SERVO_UPDATE_INTERVAL)

    def _move_toward(self, current: int, target: int, step: int) -> int:
        """Fokozatos közelítés a célértékhez."""
        if abs(target - current) <= step:
            return target
        return current + step if target > current else current - step

    def get_position(self) -> dict:
        """Aktuális pozíció lekérése normalizált értékként."""
        pan_norm = (self._pan_pw - SERVO_MID_PW) / (SERVO_MAX_PW - SERVO_MID_PW)
        tilt_norm = (self._tilt_pw - SERVO_MID_PW) / (SERVO_MAX_PW - SERVO_MID_PW)
        return {"pan": round(pan_norm, 3), "tilt": round(tilt_norm, 3)}

    def set_video_enabled(self, enabled: bool):
        """Videó stream engedélyezés/tiltás."""
        self._video_enabled = enabled
        logger.info(f"Videó stream: {'engedélyezve' if enabled else 'tiltva'}")

    def is_video_enabled(self) -> bool:
        """Videó stream állapot lekérése."""
        return self._video_enabled

    def cleanup(self):
        """Erőforrások felszabadítása."""
        self._running = False
        if self._servo_thread:
            self._servo_thread.join(timeout=2.0)
        if self._pi and not self.simulation:
            # Szervók leállítása (0 = PWM kikapcsolás)
            self._pi.set_servo_pulsewidth(PAN_PIN, 0)
            self._pi.set_servo_pulsewidth(TILT_PIN, 0)
            self._pi.stop()
        logger.info("Kamera PTZ leállítva")
