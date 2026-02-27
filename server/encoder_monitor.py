"""
Enkóder figyelő modul
- 4 inkrementális enkóder (100 PPR) figyelése pigpio callback-kel
- RPM számítás
- Kerék megállás detektálás
"""

import logging
import threading
import time
from collections import deque
from typing import Dict

try:
    import pigpio
    PIGPIO_AVAILABLE = True
except ImportError:
    PIGPIO_AVAILABLE = False

logger = logging.getLogger(__name__)

# Enkóder GPIO pin kiosztás
ENCODER_PINS = {
    "left_1":  {"a": 2,  "b": 3},
    "left_2":  {"a": 4,  "b": 14},
    "right_1": {"a": 15, "b": 17},
    "right_2": {"a": 27, "b": 22},
}

PULSES_PER_REVOLUTION = 100   # 100 PPR enkóder
MAX_RPM = 3350                 # Motor max fordulatszám
RPM_SAMPLE_INTERVAL = 0.1     # RPM számítás intervallum (másodperc)
STALL_THRESHOLD_RPM = 10.0    # Ez alatti RPM = megállt kerék
STALL_MIN_SETPOINT = 0.05     # Ez alatti setpoint = szándékosan áll


class EncoderMonitor:
    """
    4 inkrementális enkóder figyelő.
    pigpio callback alapú impulzus számlálás.
    RPM számítás és kerék megállás detektálás.
    """

    def __init__(self, simulation: bool = False):
        self.simulation = simulation or not PIGPIO_AVAILABLE
        self._lock = threading.Lock()

        # Impulzus számlálók
        self._pulse_counts: Dict[str, int] = {
            name: 0 for name in ENCODER_PINS
        }

        # RPM értékek
        self._rpm: Dict[str, float] = {
            name: 0.0 for name in ENCODER_PINS
        }

        # Forgásirány (1 = előre, -1 = hátra)
        self._direction: Dict[str, int] = {
            name: 1 for name in ENCODER_PINS
        }

        # Megállás állapot
        self._stall_state: Dict[str, bool] = {
            name: False for name in ENCODER_PINS
        }

        # pigpio kapcsolat és callback-ek
        self._pi = None
        self._callbacks = []
        self._running = False
        self._rpm_thread = None

        # Szimuláció: szimulált RPM értékek
        self._sim_target_rpm: Dict[str, float] = {
            name: 0.0 for name in ENCODER_PINS
        }

        if not self.simulation:
            try:
                self._pi = pigpio.pi()
                if not self._pi.connected:
                    raise RuntimeError("pigpio démon nem fut")
            except Exception as e:
                logger.error(f"pigpio kapcsolat hiba: {e}")
                self.simulation = True

        if self.simulation:
            logger.info("Enkóder figyelő SZIMULÁCIÓ módban fut")

    def start(self):
        """Enkóder figyelő indítása."""
        if not self.simulation and self._pi:
            self._setup_callbacks()

        self._running = True
        self._rpm_thread = threading.Thread(
            target=self._rpm_calculation_loop,
            daemon=True,
            name="EncoderRPMLoop"
        )
        self._rpm_thread.start()
        logger.info("Enkóder figyelő elindítva")

    def _setup_callbacks(self):
        """pigpio callback-ek beállítása minden enkóderhez."""
        for name, pins in ENCODER_PINS.items():
            self._pi.set_mode(pins["a"], pigpio.INPUT)
            self._pi.set_mode(pins["b"], pigpio.INPUT)
            self._pi.set_pull_up_down(pins["a"], pigpio.PUD_UP)
            self._pi.set_pull_up_down(pins["b"], pigpio.PUD_UP)

            # A csatorna callback (impulzus számolás)
            cb = self._pi.callback(
                pins["a"],
                pigpio.RISING_EDGE,
                self._make_callback(name, pins["b"])
            )
            self._callbacks.append(cb)

        logger.info("Enkóder callback-ek beállítva")

    def _make_callback(self, name: str, b_pin: int):
        """Enkóder callback factory."""
        def callback(gpio, level, tick):
            # B csatorna állapota meghatározza az irányt
            b_state = self._pi.read(b_pin)
            with self._lock:
                self._pulse_counts[name] += 1
                self._direction[name] = 1 if b_state == 0 else -1
        return callback

    def _rpm_calculation_loop(self):
        """RPM számítás periodikusan (10 Hz)."""
        last_counts = {name: 0 for name in ENCODER_PINS}
        last_time = time.time()

        while self._running:
            time.sleep(RPM_SAMPLE_INTERVAL)
            now = time.time()
            dt = now - last_time
            last_time = now

            with self._lock:
                current_counts = dict(self._pulse_counts)

            for name in ENCODER_PINS:
                delta = current_counts[name] - last_counts[name]
                last_counts[name] = current_counts[name]

                if self.simulation:
                    # Szimuláció: fokozatosan közelít a célhoz
                    target = self._sim_target_rpm.get(name, 0.0)
                    current = self._rpm[name]
                    self._rpm[name] = current + (target - current) * 0.3
                else:
                    # Valós RPM számítás
                    # delta impulzus / dt másodperc / PPR * 60 = RPM
                    rpm = (delta / dt / PULSES_PER_REVOLUTION) * 60.0
                    with self._lock:
                        self._rpm[name] = abs(rpm)

    def set_simulation_target(self, left_speed: float, right_speed: float):
        """Szimuláció: célsebesség beállítása RPM-ben."""
        if self.simulation:
            self._sim_target_rpm["left_1"] = abs(left_speed) * MAX_RPM
            self._sim_target_rpm["left_2"] = abs(left_speed) * MAX_RPM
            self._sim_target_rpm["right_1"] = abs(right_speed) * MAX_RPM
            self._sim_target_rpm["right_2"] = abs(right_speed) * MAX_RPM

    def get_left_rpm(self) -> float:
        """Bal oldali átlag RPM."""
        return (self._rpm.get("left_1", 0.0) + self._rpm.get("left_2", 0.0)) / 2.0

    def get_right_rpm(self) -> float:
        """Jobb oldali átlag RPM."""
        return (self._rpm.get("right_1", 0.0) + self._rpm.get("right_2", 0.0)) / 2.0

    def get_all_rpm(self) -> Dict[str, float]:
        """Minden enkóder RPM értéke."""
        return dict(self._rpm)

    def check_stall(self, setpoints: Dict[str, float]) -> Dict[str, bool]:
        """
        Kerék megállás ellenőrzés.
        Ha a setpoint nem nulla, de az RPM nulla → megállt.
        Visszaadja a megállt kerekek nevét.
        """
        stalled = {}
        for name in ENCODER_PINS:
            setpoint = abs(setpoints.get(name, 0.0))
            rpm = self._rpm.get(name, 0.0)

            is_stalled = (
                setpoint > STALL_MIN_SETPOINT and
                rpm < STALL_THRESHOLD_RPM
            )

            # Csak akkor jelezzük, ha az állapot megváltozott
            prev_stall = self._stall_state.get(name, False)
            if is_stalled and not prev_stall:
                stalled[name] = True
                logger.warning(f"Kerék megállt: {name} (setpoint={setpoint:.2f}, rpm={rpm:.1f})")
            elif not is_stalled and prev_stall:
                logger.info(f"Kerék újra forog: {name}")

            self._stall_state[name] = is_stalled

        return stalled

    def cleanup(self):
        """Erőforrások felszabadítása."""
        self._running = False
        if self._rpm_thread:
            self._rpm_thread.join(timeout=2.0)
        for cb in self._callbacks:
            try:
                cb.cancel()
            except Exception:
                pass
        if self._pi and not self.simulation:
            self._pi.stop()
        logger.info("Enkóder figyelő leállítva")
