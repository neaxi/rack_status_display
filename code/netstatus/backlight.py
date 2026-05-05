"""
Backlight control via GPIO PWM.

The ILI9488 boards in use ignore luma's `device.contrast()`, so we
drive the BL line directly with software PWM from RPi.GPIO.

References:
    RPi.GPIO PWM: https://sourceforge.net/p/raspberry-gpio-python/wiki/PWM/
"""
from __future__ import annotations

import logging
from typing import Optional

log = logging.getLogger(__name__)

# Import RPi.GPIO lazily/optionally so this module is importable on a
# dev machine (e.g. Windows) where the package is unavailable. On the
# target Pi the import succeeds and PWM is real.
try:
    import RPi.GPIO as GPIO  # type: ignore[import-not-found]
    _GPIO_AVAILABLE: bool = True
except Exception as _exc:  # noqa: BLE001 - any failure means "no GPIO"
    GPIO = None  # type: ignore[assignment]
    _GPIO_AVAILABLE = False
    log.warning("RPi.GPIO not available (%s); backlight will be a no-op", _exc)


class Backlight:
    """
    Software-PWM driver for the LCD backlight pin.

    Duty cycle is expressed as a percentage in [0, 100]. 0 = off,
    100 = full brightness. Out-of-range values are clamped.

    Safe to instantiate even when RPi.GPIO is missing: every method
    becomes a no-op so the rest of the app keeps running.
    """

    def __init__(self, pin: int, freq_hz: int = 1000, initial_pct: float = 100.0) -> None:
        self._pin: int = int(pin)
        self._freq_hz: int = int(freq_hz)
        self._pwm = None  # type: Optional[object]
        self._duty: float = self._clamp(initial_pct)

        if not _GPIO_AVAILABLE:
            return

        try:
            GPIO.setwarnings(False)
            GPIO.setmode(GPIO.BCM)
            GPIO.setup(self._pin, GPIO.OUT)
            self._pwm = GPIO.PWM(self._pin, self._freq_hz)
            self._pwm.start(self._duty)
            log.info(
                "backlight PWM started on GPIO%d @ %d Hz, duty=%.1f%%",
                self._pin, self._freq_hz, self._duty,
            )
        except Exception as exc:  # noqa: BLE001
            log.exception("failed to init backlight PWM: %s", exc)
            self._pwm = None

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------
    def set(self, duty_pct: float) -> None:
        """Set the duty cycle (0-100). Silently clamps and ignores errors."""
        new_duty: float = self._clamp(duty_pct)
        self._duty = new_duty
        if self._pwm is None:
            return
        try:
            self._pwm.ChangeDutyCycle(new_duty)  # type: ignore[attr-defined]
        except Exception as exc:  # noqa: BLE001
            log.warning("ChangeDutyCycle(%s) failed: %s", new_duty, exc)

    def close(self) -> None:
        """Stop PWM and release the GPIO pin. Idempotent."""
        if self._pwm is not None:
            try:
                self._pwm.stop()  # type: ignore[attr-defined]
            except Exception as exc:  # noqa: BLE001
                log.warning("pwm.stop() failed: %s", exc)
            self._pwm = None
        if _GPIO_AVAILABLE:
            try:
                GPIO.cleanup(self._pin)
            except Exception as exc:  # noqa: BLE001
                log.warning("GPIO.cleanup(%d) failed: %s", self._pin, exc)

    # ------------------------------------------------------------------
    # Internals
    # ------------------------------------------------------------------
    @staticmethod
    def _clamp(value: float) -> float:
        if value < 0.0:
            return 0.0
        if value > 100.0:
            return 100.0
        return float(value)
