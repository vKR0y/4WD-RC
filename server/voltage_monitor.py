"""
Feszültség mérő modul
- ADC alapú akkumulátor feszültség mérés
- MCP3008 (SPI) vagy ADS1115 (I2C) támogatás
- Alacsony töltöttség figyelmeztetés
"""

import logging
import threading
import time

try:
    import spidev
    SPIDEV_AVAILABLE = True
except ImportError:
    SPIDEV_AVAILABLE = False

try:
    import smbus2
    SMBUS_AVAILABLE = True
except ImportError:
    SMBUS_AVAILABLE = False

logger = logging.getLogger(__name__)

# Akkumulátor paraméterek (módosítható)
BATTERY_MAX_VOLTAGE = 12.6   # Teli LiPo 3S (V)
BATTERY_MIN_VOLTAGE = 9.6    # Lemerült LiPo 3S (V)
BATTERY_LOW_THRESHOLD = 20.0  # Alacsony töltöttség figyelmeztetés (%)
LOW_BATTERY_ALERT_INTERVAL = 60  # Figyelmeztetés ismétlési idő (másodperc)

# Feszültségosztó arány (ha van)
# Pl. 100kΩ + 10kΩ osztó: ratio = (100+10)/10 = 11
VOLTAGE_DIVIDER_RATIO = 11.0

# ADC referencia feszültség
ADC_VREF = 3.3  # Raspberry Pi 3.3V

# MCP3008 csatorna
MCP3008_CHANNEL = 0

# Mérési intervallum
MEASURE_INTERVAL = 5.0  # másodperc


class VoltageMonitor:
    """
    Akkumulátor feszültség mérő.
    MCP3008 SPI ADC-t használ alapértelmezetten.
    Szimuláció módban szimulált értékeket ad vissza.
    """

    def __init__(self, simulation: bool = False):
        self.simulation = simulation or not SPIDEV_AVAILABLE
        self._lock = threading.Lock()

        self._voltage: float = BATTERY_MAX_VOLTAGE
        self._battery_pct: float = 100.0
        self._is_low: bool = False
        self._last_low_alert: float = 0.0

        # SPI kapcsolat (MCP3008)
        self._spi = None

        if not self.simulation:
            try:
                self._spi = spidev.SpiDev()
                self._spi.open(0, 0)  # Bus 0, Device 0
                self._spi.max_speed_hz = 1350000
                logger.info("MCP3008 SPI ADC inicializálva")
            except Exception as e:
                logger.error(f"SPI ADC inicializálás hiba: {e}")
                self.simulation = True

        if self.simulation:
            logger.info("Feszültség mérő SZIMULÁCIÓ módban fut")
            # Szimuláció: fokozatosan csökkenő töltöttség
            self._sim_voltage = BATTERY_MAX_VOLTAGE

        # Mérési szál
        self._running = True
        self._measure_thread = threading.Thread(
            target=self._measure_loop,
            daemon=True,
            name="VoltageMonitorLoop"
        )
        self._measure_thread.start()

    def _read_mcp3008(self, channel: int) -> float:
        """MCP3008 ADC olvasás (0-1023 érték)."""
        if channel < 0 or channel > 7:
            raise ValueError(f"Érvénytelen csatorna: {channel}")

        # MCP3008 SPI protokoll
        adc = self._spi.xfer2([1, (8 + channel) << 4, 0])
        data = ((adc[1] & 3) << 8) + adc[2]
        return data

    def _measure_loop(self):
        """Feszültség mérési hurok."""
        while self._running:
            try:
                if self.simulation:
                    # Szimuláció: lassan csökken a töltöttség
                    self._sim_voltage = max(
                        BATTERY_MIN_VOLTAGE,
                        self._sim_voltage - 0.001
                    )
                    voltage = self._sim_voltage
                else:
                    # Valós mérés
                    raw = self._read_mcp3008(MCP3008_CHANNEL)
                    # ADC érték → feszültség konverzió
                    adc_voltage = (raw / 1023.0) * ADC_VREF
                    voltage = adc_voltage * VOLTAGE_DIVIDER_RATIO

                # Töltöttség százalék számítás
                pct = (voltage - BATTERY_MIN_VOLTAGE) / (BATTERY_MAX_VOLTAGE - BATTERY_MIN_VOLTAGE) * 100.0
                pct = max(0.0, min(100.0, pct))

                with self._lock:
                    self._voltage = voltage
                    self._battery_pct = pct
                    self._is_low = pct <= BATTERY_LOW_THRESHOLD

            except Exception as e:
                logger.error(f"Feszültség mérési hiba: {e}")

            time.sleep(MEASURE_INTERVAL)

    def get_voltage(self) -> float:
        """Aktuális feszültség (V)."""
        with self._lock:
            return self._voltage

    def get_battery_percent(self) -> float:
        """Akkumulátor töltöttség (%)."""
        with self._lock:
            return self._battery_pct

    def is_low_battery(self) -> bool:
        """
        Alacsony töltöttség ellenőrzés.
        Csak akkor ad True-t, ha az utolsó figyelmeztetés óta
        eltelt a megadott idő (nem küld folyamatosan alertet).
        """
        with self._lock:
            is_low = self._is_low

        if is_low:
            now = time.time()
            if now - self._last_low_alert >= LOW_BATTERY_ALERT_INTERVAL:
                self._last_low_alert = now
                return True
        return False

    def cleanup(self):
        """Erőforrások felszabadítása."""
        self._running = False
        if self._measure_thread:
            self._measure_thread.join(timeout=2.0)
        if self._spi:
            self._spi.close()
        logger.info("Feszültség mérő leállítva")
