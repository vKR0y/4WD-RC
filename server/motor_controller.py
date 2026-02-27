"""
Motor vezérlő modul
- 4 DC motor PWM vezérlés (2 bal, 2 jobb oldal)
- simple-pid alapú PID szabályozás
- Csúszó kerekes (tank) kormányzás
"""

import logging
import threading
import time
from typing import Dict, Tuple

try:
    import pigpio
    PIGPIO_AVAILABLE = True
except ImportError:
    PIGPIO_AVAILABLE = False

try:
    from simple_pid import PID
    SIMPLE_PID_AVAILABLE = True
except ImportError:
    SIMPLE_PID_AVAILABLE = False

logger = logging.getLogger(__name__)

# GPIO pin kiosztás (módosítható)
MOTOR_PINS = {
    # Bal oldal (left_1, left_2)
    "left_1": {"pwm": 12, "dir_a": 5,  "dir_b": 6},
    "left_2": {"pwm": 13, "dir_a": 19, "dir_b": 26},
    # Jobb oldal (right_1, right_2)
    "right_1": {"pwm": 18, "dir_a": 20, "dir_b": 21},
    "right_2": {"pwm": 19, "dir_a": 16, "dir_b": 24},
}

PWM_FREQUENCY = 1000   # Hz
MAX_RPM = 3350         # Motor max fordulatszám
PWM_MAX = 255          # pigpio PWM max érték (0-255)


class MotorController:
    """
    4 motoros DC jármű vezérlő.
    Tank (csúszó kerekes) kormányzás: bal és jobb oldal külön sebességgel.
    PID szabályozás az enkóder visszajelzés alapján.
    """

    def __init__(self, simulation: bool = False):
        self.simulation = simulation or not PIGPIO_AVAILABLE
        self._lock = threading.Lock()

        # Kívánt sebességek (-1.0 ... +1.0)
        self._left_setpoint: float = 0.0
        self._right_setpoint: float = 0.0

        # Aktuális PWM értékek
        self._left_pwm: float = 0.0
        self._right_pwm: float = 0.0

        # PID szabályozók (bal és jobb oldalhoz)
        if SIMPLE_PID_AVAILABLE:
            self._pid_left = PID(
                Kp=0.8, Ki=0.1, Kd=0.05,
                setpoint=0,
                output_limits=(-1.0, 1.0),
                sample_time=0.05
            )
            self._pid_right = PID(
                Kp=0.8, Ki=0.1, Kd=0.05,
                setpoint=0,
                output_limits=(-1.0, 1.0),
                sample_time=0.05
            )
        else:
            self._pid_left = None
            self._pid_right = None
            logger.warning("simple-pid nem elérhető, PID szabályozás kikapcsolva")

        # pigpio kapcsolat
        self._pi = None
        self._running = False
        self._control_thread = None

        if not self.simulation:
            try:
                self._pi = pigpio.pi()
                if not self._pi.connected:
                    raise RuntimeError("pigpio démon nem fut")
            except Exception as e:
                logger.error(f"pigpio kapcsolat hiba: {e}")
                self.simulation = True

        if self.simulation:
            logger.info("Motor vezérlő SZIMULÁCIÓ módban fut")

    def start(self):
        """Motor vezérlő indítása."""
        if not self.simulation and self._pi:
            self._init_gpio()

        self._running = True
        self._control_thread = threading.Thread(
            target=self._control_loop,
            daemon=True,
            name="MotorControlLoop"
        )
        self._control_thread.start()
        logger.info("Motor vezérlő elindítva")

    def _init_gpio(self):
        """GPIO pinek inicializálása."""
        for motor_name, pins in MOTOR_PINS.items():
            self._pi.set_mode(pins["pwm"], pigpio.OUTPUT)
            self._pi.set_mode(pins["dir_a"], pigpio.OUTPUT)
            self._pi.set_mode(pins["dir_b"], pigpio.OUTPUT)
            self._pi.set_PWM_frequency(pins["pwm"], PWM_FREQUENCY)
            self._pi.set_PWM_dutycycle(pins["pwm"], 0)
            self._pi.write(pins["dir_a"], 0)
            self._pi.write(pins["dir_b"], 0)
        logger.info("GPIO pinek inicializálva")

    def set_speed(self, left: float, right: float):
        """
        Sebesség beállítása.
        left, right: -1.0 (teljes hátra) ... +1.0 (teljes előre)
        """
        left = max(-1.0, min(1.0, left))
        right = max(-1.0, min(1.0, right))

        with self._lock:
            self._left_setpoint = left
            self._right_setpoint = right

            if self._pid_left:
                self._pid_left.setpoint = left
            if self._pid_right:
                self._pid_right.setpoint = right

        if self.simulation:
            logger.debug(f"[SIM] Motor sebesség: bal={left:.2f}, jobb={right:.2f}")

    def update_encoder_feedback(self, left_rpm: float, right_rpm: float):
        """
        Enkóder visszajelzés frissítése a PID szabályozóhoz.
        RPM értékeket normalizálja -1.0 ... +1.0 tartományra.
        """
        left_normalized = left_rpm / MAX_RPM
        right_normalized = right_rpm / MAX_RPM

        with self._lock:
            if self._pid_left:
                correction_left = self._pid_left(left_normalized)
                self._left_pwm = max(-1.0, min(1.0, self._left_setpoint + correction_left))
            else:
                self._left_pwm = self._left_setpoint

            if self._pid_right:
                correction_right = self._pid_right(right_normalized)
                self._right_pwm = max(-1.0, min(1.0, self._right_setpoint + correction_right))
            else:
                self._right_pwm = self._right_setpoint

    def _control_loop(self):
        """Motor vezérlő hurok (50 Hz)."""
        while self._running:
            try:
                with self._lock:
                    left = self._left_pwm if self._pid_left else self._left_setpoint
                    right = self._right_pwm if self._pid_right else self._right_setpoint

                if not self.simulation and self._pi:
                    self._apply_motor("left_1", left)
                    self._apply_motor("left_2", left)
                    self._apply_motor("right_1", right)
                    self._apply_motor("right_2", right)

            except Exception as e:
                logger.error(f"Motor vezérlő hiba: {e}")

            time.sleep(0.02)  # 50 Hz

    def _apply_motor(self, motor_name: str, speed: float):
        """
        PWM és irány jel alkalmazása egy motorra.
        speed: -1.0 ... +1.0
        """
        pins = MOTOR_PINS[motor_name]
        pwm_value = int(abs(speed) * PWM_MAX)
        pwm_value = max(0, min(PWM_MAX, pwm_value))

        if speed > 0.01:
            # Előre
            self._pi.write(pins["dir_a"], 1)
            self._pi.write(pins["dir_b"], 0)
        elif speed < -0.01:
            # Hátra
            self._pi.write(pins["dir_a"], 0)
            self._pi.write(pins["dir_b"], 1)
        else:
            # Stop
            self._pi.write(pins["dir_a"], 0)
            self._pi.write(pins["dir_b"], 0)
            pwm_value = 0

        self._pi.set_PWM_dutycycle(pins["pwm"], pwm_value)

    def get_setpoints(self) -> Dict[str, float]:
        """Aktuális sebesség setpointok lekérése."""
        with self._lock:
            return {
                "left_1": self._left_setpoint,
                "left_2": self._left_setpoint,
                "right_1": self._right_setpoint,
                "right_2": self._right_setpoint,
            }

    def stop_all(self):
        """Minden motor leállítása."""
        self.set_speed(0.0, 0.0)
        if not self.simulation and self._pi:
            for motor_name, pins in MOTOR_PINS.items():
                self._pi.set_PWM_dutycycle(pins["pwm"], 0)
                self._pi.write(pins["dir_a"], 0)
                self._pi.write(pins["dir_b"], 0)
        logger.info("Minden motor leállítva")

    def cleanup(self):
        """Erőforrások felszabadítása."""
        self._running = False
        if self._control_thread:
            self._control_thread.join(timeout=2.0)
        self.stop_all()
        if self._pi and not self.simulation:
            self._pi.stop()
        logger.info("Motor vezérlő leállítva")
