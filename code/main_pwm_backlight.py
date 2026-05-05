"""
Network-status LCD entrypoint.

Wires the scanner and the renderer together. One main thread runs the
render loop at ~1 Hz; a worker thread runs scans on the configured
interval. SIGINT/SIGTERM cleans the screen and exits.

Usage:
    python3 main.py
"""
from __future__ import annotations

import logging
import signal
import sys
import threading
import time
from typing import Any

from luma.core.interface.serial import spi
from luma.lcd.device import ili9488

from config import CONFIG, ENDPOINTS
from netstatus.backlight import Backlight
from netstatus.gui import Renderer
from netstatus.scanner import Endpoint, Scanner

log = logging.getLogger("netstatus")


def _build_device(cfg: dict[str, Any]):
    """Initialise the ILI9488 over SPI according to config."""
    serial = spi(
        port=cfg["spi_port"],
        device=cfg["spi_device"],
        gpio_DC=cfg["gpio_dc"],
        gpio_RST=cfg["gpio_rst"],
        bus_speed_hz=cfg["spi_bus_speed_hz"],
    )
    device = ili9488(serial, rotate=cfg["rotate"])
    # NOTE: backlight is driven separately via PWM (see Backlight),
    # because device.contrast() is a no-op on the ILI9488 boards
    # we use.
    return device


def _build_backlight(cfg: dict[str, Any]) -> Backlight:
    """Initialise PWM-driven backlight from config."""
    return Backlight(
        pin=int(cfg["gpio_backlight"]),
        freq_hz=int(cfg["backlight_pwm_freq_hz"]),
        initial_pct=float(cfg["backlight"]),
    )


def _build_scanner(cfg: dict[str, Any]) -> Scanner:
    endpoints = [Endpoint(name=e["name"], target=e["target"]) for e in ENDPOINTS]
    return Scanner(
        endpoints=endpoints,
        history_size=int(cfg["history_size"]),
        ping_timeout_s=float(cfg["ping_timeout_s"]),
    )


def _scan_worker(
    scanner: Scanner,
    interval_s: float,
    stop_event: threading.Event,
) -> None:
    """Run scans on `interval_s` cadence until told to stop."""
    # Run one scan immediately so the first frame has data.
    while not stop_event.is_set():
        try:
            scanner.scan_once()
        except Exception as exc:  # noqa: BLE001
            log.exception("scan_once raised: %s", exc)
        # Sleep in small chunks so shutdown is responsive.
        slept = 0.0
        while slept < interval_s and not stop_event.is_set():
            time.sleep(0.5)
            slept += 0.5


def main() -> int:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    device = _build_device(CONFIG)
    backlight = _build_backlight(CONFIG)
    renderer = Renderer(device, CONFIG)
    scanner = _build_scanner(CONFIG)

    stop_event = threading.Event()
    worker = threading.Thread(
        target=_scan_worker,
        name="scanner",
        args=(scanner, float(CONFIG["scan_interval_s"]), stop_event),
        daemon=True,
    )
    worker.start()

    def _handle_signal(signum: int, _frame) -> None:
        log.info("signal %d received, shutting down", signum)
        stop_event.set()

    signal.signal(signal.SIGINT, _handle_signal)
    signal.signal(signal.SIGTERM, _handle_signal)

    render_interval = float(CONFIG["render_interval_s"])

    try:
        while not stop_event.is_set():
            states = scanner.snapshot()
            renderer.render(states, scanner.last_scan_at)
            # time.sleep is interrupted by signals on POSIX, which is fine.
            time.sleep(render_interval)
    finally:
        stop_event.set()
        worker.join(timeout=2.0)
        renderer.clear()
        # Turn the backlight off after blanking the framebuffer, so the
        # screen goes dark rather than showing a black panel still lit.
        backlight.set(0)
        backlight.close()
        log.info("clean exit")

    return 0


if __name__ == "__main__":
    sys.exit(main())
