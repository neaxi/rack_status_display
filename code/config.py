"""
Static configuration for the network-status display.

Edit the ENDPOINTS list and the CONFIG dict to taste; everything else
in the project reads from here. The file is intentionally a plain
Python module (no YAML/JSON) because this device is set up once and
rarely touched.
"""

from __future__ import annotations

from typing import Any

# ---------------------------------------------------------------------------
# Endpoints to monitor.
#   name   - short label shown on the LCD (keep it < ~16 chars)
#   target - hostname or IP address; passed verbatim to `ping`
# ---------------------------------------------------------------------------
ENDPOINTS: list[dict[str, str]] = [
    {"name": "Gateway", "target": "192.168.1.1"},
    #    {"name": "Proxmox", "target": "192.168.1.8"},
    {"name": "DNS+DHCP", "target": "192.168.1.2"},
    {"name": "TrueNAS", "target": "192.168.1.10"},
    {"name": "Home Assist", "target": "192.168.1.6"},
    {"name": "UrBackup", "target": "192.168.1.3"},
    {"name": "VF Gateway", "target": "192.168.2.1"},
    {"name": "Internet", "target": "nix.cz"},
]

# ---------------------------------------------------------------------------
# Runtime / rendering configuration.
# ---------------------------------------------------------------------------
CONFIG: dict[str, Any] = {
    # Scan cadence (seconds between full sweeps).
    "scan_interval_s": 45,

    # Per-ping wait (seconds). Passed to `ping -W`.
    "ping_timeout_s": 1,
    
    # Number of historical scan results kept per endpoint and shown as
    # glyphs. 3-5 is sensible; deque maxlen handles eviction.
    "history_size": 5,
    
    # Backlight brightness as PWM duty cycle, percent (0-100).
    # 0 = off, 100 = full. luma's device.contrast() is ignored on the
    # ILI9488 boards we use, so we drive the BL pin directly with
    # software PWM from RPi.GPIO. See netstatus/backlight.py.
    "backlight": 80,

    # GPIO pin (BCM numbering) wired to the LCD backlight (BL/LED+).
    # GPIO18 is hardware-PWM capable on the Pi; software PWM still
    # works on any free GPIO if your wiring uses a different pin.
    "gpio_backlight": 18,

    # PWM frequency (Hz). 1 kHz is high enough to be flicker-free and
    # low enough that software PWM doesn't burn CPU on the Pi 1B.
    "backlight_pwm_freq_hz": 1000,

    # luma rotation. 1 = 90deg (portrait, ribbon at top), 3 = 270deg.
    "rotate": 1,

    # SPI wiring. Defaults match the standard ILI9488 hat / breadboard.
    "spi_port": 0,
    "spi_device": 0,
    "gpio_dc": 23,
    "gpio_rst": 24,
    "spi_bus_speed_hz": 16_000_000,
    
    # UI toggles.
    "show_aggregate_pip": True,

    # Refresh interval for the render loop (seconds). Even though the
    # header timestamp only changes when a scan completes, we still
    # repaint at this cadence to react to scanner state changes
    # promptly. 1 s is plenty.
    "render_interval_s": 1.0,

    # Fonts. DejaVu ships with Raspbian at this path; adjust if needed.
    "font_path": "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "font_path_bold": "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",

    # Font sizes (pixels). Tuned for 320x480 portrait.
    "font_size_header": 16,
    "font_size_name": 18,
    "font_size_status": 16,
    "font_size_glyph": 22,

    # Colors (R, G, B).
    "colors": {
        "bg": (0, 0, 0),
        "fg": (240, 240, 240),
        "muted": (160, 160, 160),
        "ok": (40, 200, 60),
        "fail": (220, 40, 40),
        "unknown": (90, 90, 90),
        "divider": (60, 60, 60),
        "header_rule": (240, 240, 240),
    },
}
