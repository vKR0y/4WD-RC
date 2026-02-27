"""
GPIO Manager modul
- 3 konfigurálható GPIO pin ki/be kapcsolása
- Állapot nyilvántartás és visszajelzés
"""

import logging
from typing import Dict

try:
    import pigpio
    PIGPIO_AVAILABLE = True
except ImportError:
    PIGPIO_AVAILABLE = False

logger = logging.getLogger(__name__)

# Alapértelmezett GPIO pinek (módosítható)
# A 3 kapcsolható GPIO pin
DEFAULT_GPIO_PINS = {
    "gpio_1": 25,   # 1. kapcsolható GPIO
    "gpio_2": 8,    # 2. kapcsolható GPIO
    "gpio_3": 7,    # 3. kapcsolható GPIO
}


class GPIOManager:
    """
    GPIO ki/be kapcsoló manager.
    3 tetszőleges GPIO pin vezérlése.
    """

    def __init__(self, simulation: bool = False, pins: Dict[str, int] = None):
        self.simulation = simulation or not PIGPIO_AVAILABLE
        self._pins = pins or DEFAULT_GPIO_PINS
        self._states: Dict[int, bool] = {}

        # pigpio kapcsolat
        self._pi = None

        if not self.simulation:
            try:
                self._pi = pigpio.pi()
                if not self._pi.connected:
                    raise RuntimeError("pigpio démon nem fut")
            except Exception as e:
                logger.error(f"pigpio kapcsolat hiba: {e}")
                self.simulation = True

        if self.simulation:
            logger.info("GPIO Manager SZIMULÁCIÓ módban fut")

        # GPIO pinek inicializálása
        self._init_pins()

    def _init_pins(self):
        """GPIO pinek inicializálása kimenetként, alapállapot: KI."""
        for name, pin in self._pins.items():
            self._states[pin] = False
            if not self.simulation and self._pi:
                self._pi.set_mode(pin, pigpio.OUTPUT)
                self._pi.write(pin, 0)
                logger.info(f"GPIO pin inicializálva: {name} = GPIO{pin}")

    def set_pin(self, pin: int, state: bool) -> bool:
        """
        GPIO pin állapot beállítása.
        Visszaadja az új állapotot.
        """
        if pin not in self._states:
            logger.warning(f"Ismeretlen GPIO pin: {pin}")
            return False

        self._states[pin] = state

        if not self.simulation and self._pi:
            self._pi.write(pin, 1 if state else 0)

        logger.info(f"GPIO{pin}: {'BE' if state else 'KI'}")
        return state

    def toggle_pin(self, pin: int) -> bool:
        """
        GPIO pin állapot váltása.
        Visszaadja az új állapotot.
        """
        current = self._states.get(pin, False)
        return self.set_pin(pin, not current)

    def get_pin_state(self, pin: int) -> bool:
        """GPIO pin aktuális állapota."""
        return self._states.get(pin, False)

    def get_all_states(self) -> Dict[int, bool]:
        """Minden GPIO pin állapota."""
        return dict(self._states)

    def get_pin_by_name(self, name: str) -> int:
        """GPIO pin szám lekérése név alapján."""
        return self._pins.get(name, -1)

    def get_pins_config(self) -> Dict[str, int]:
        """GPIO pin konfiguráció lekérése."""
        return dict(self._pins)

    def cleanup(self):
        """Erőforrások felszabadítása - minden pin KI."""
        for name, pin in self._pins.items():
            if not self.simulation and self._pi:
                self._pi.write(pin, 0)
            self._states[pin] = False

        if self._pi and not self.simulation:
            self._pi.stop()

        logger.info("GPIO Manager leállítva")
