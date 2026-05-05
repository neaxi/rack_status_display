# AGENTS.md — raspi1+LCD network status display

Context for future LLM-assisted sessions. Read this before changing
anything; it captures the *why*, not just the *what*.

---

## 1. Purpose

A Raspberry Pi 1 Model B drives an ILI9488 SPI LCD mounted in a rack.
The screen shows reachability of a small list of network endpoints,
refreshed periodically. Always-on, no input devices, no network
exposure of the Pi itself beyond the things being pinged.

## 2. Hardware

| Item        | Detail                                    |
|-------------|-------------------------------------------|
| SBC         | Raspberry Pi 1B (ARMv6, 700 MHz, 512 MB)  |
| Display     | ILI9488 SPI LCD, native 480×320           |
| Orientation | **Portrait, 320 wide × 480 tall**         |
| OS          | Raspberry Pi OS (Debian-based), Python 3  |
| Library     | `luma.lcd` / `luma.core` / Pillow / RPi.GPIO |

Wiring is whatever the user already has working. SPI bus + DC + RST
GPIOs are read from `code/config.py` (`spi_port`, `spi_device`,
`gpio_dc`, `gpio_rst`, `spi_bus_speed_hz`).

## 3. File layout

```
raspi1+LCD/
├── AGENTS.md                # this file
├── 3dmodels/                # case STLs (out of scope here)
└── code/
    ├── requirements.txt     # luma.lcd, Pillow, RPi.GPIO
    ├── config.py            # ENDPOINTS list + CONFIG dict (single source of truth)
    ├── main.py              # entrypoint: device + scanner + renderer + signals
    ├── netstatus.service    # systemd unit (drop-in)
    └── netstatus/
        ├── __init__.py
        ├── probes.py        # ping_host() — subprocess to /bin/ping
        ├── scanner.py       # Endpoint, EndpointState, Scanner (deque history)
        ├── backlight.py     # Backlight — RPi.GPIO software PWM
        └── gui.py           # Renderer — luma canvas + PIL.ImageDraw
```

## 4. Responsibilities

- **`config.py`** — only place to change endpoints, intervals, colors,
  fonts, GPIO/SPI wiring. Hardcoded by design (set-and-forget device).
- **`probes.py`** — pure function `ping_host(target, timeout_s) -> bool`.
  Shells out to `/bin/ping` (`-c 1 -W <int> -n`). Never raises.
- **`scanner.py`**
  - `Endpoint(name, target)` — frozen dataclass.
  - `EndpointState(endpoint, history: deque[bool], last_checked)`.
  - `Scanner` — owns the `dict[str, EndpointState]`, holds a
    `threading.Lock`, exposes `scan_once()`, `snapshot()`, and
    `last_scan_at`. History is a `deque(maxlen=history_size)`.
- **`gui.py`** — `Renderer.render(states, last_scan_at)` paints one
  frame via `luma.core.render.canvas`. `Renderer.clear()` blanks on
  shutdown. Layout constants are class attributes; tweak there.
- **`backlight.py`** — `Backlight(pin, freq_hz, initial_pct)` wraps
  `RPi.GPIO.PWM` to drive the LCD's BL line. Exposes `set(pct)` and
  `close()`. Falls back to a no-op if `RPi.GPIO` can't be imported
  (handy when developing off-Pi).
- **`main.py`** — initialises the device + backlight, starts a scan
  worker thread, runs the render loop, handles `SIGINT`/`SIGTERM`,
  blanks the screen and shuts the backlight down on exit.

## 5. Configuration keys (CONFIG dict)

| Key                    | Default | Meaning                               |
|------------------------|---------|---------------------------------------|
| `scan_interval_s`      | 45      | Seconds between full sweeps           |
| `ping_timeout_s`       | 1       | Per-target wait, passed to `ping -W`  |
| `history_size`         | 3       | Number of history glyphs per endpoint |
| `backlight`            | 80      | PWM duty cycle (0–100 %)              |
| `gpio_backlight`       | 18      | BCM pin driving BL/LED+ (PWM)         |
| `backlight_pwm_freq_hz`| 1000    | PWM frequency (Hz)                    |
| `rotate`               | 1       | luma rotation; 1 = portrait           |
| `spi_port`/`spi_device`| 0/0     | SPI device                            |
| `gpio_dc`/`gpio_rst`   | 23/24   | Control GPIOs                         |
| `spi_bus_speed_hz`     | 16 MHz  | SPI clock                             |
| `render_interval_s`    | 1.0     | Render loop tick                      |
| `show_aggregate_pip`   | True    | Coloured circle in the header         |
| `font_path` / `_bold`  | DejaVu  | TTF paths; falls back to PIL default  |
| `font_size_*`          | —       | px sizes for header/name/status/glyph |
| `colors`               | dict    | RGB tuples used everywhere            |

`ENDPOINTS` is a list of `{"name": str, "target": str}`.

## 6. UI layout

Portrait 320×480.

```
y=0   ┌───────────────────────────────────────┐
      │ ●  Last scan: YYYY-MM-DD HH:MM:SS     │  header
y=30  ├───────────────────────────────────────┤  2 px white rule
      │ Router                          OK    │
      │ 192.168.1.1                ✓ ✓ ✓     │  endpoint block
      ├ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ── ─ ─ ─ ─ ─┤  1 px dark gray
      │ Internet                       FAIL   │
      │ 1.1.1.1                    ✓ ✗ ✗     │
      ...
```

- Aggregate pip: green = all OK, red = any FAIL, gray = no data yet.
- History glyphs (oldest→newest, right-aligned): `✓` green, `✗` red,
  `·` gray for missing samples.
- If the endpoint count exceeds the available height (min 56 px per
  block), only the first N are shown and `+K more` is printed bottom-
  right.

## 7. How to run

```bash
# on the Pi
cd ~/scanner/code
python3 -m pip install -r requirements.txt
python3 main.py
```

As a service:

```bash
sudo cp code/scanner.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now scanner.service
journalctl -u scanner.service -f
```

The unit assumes the project lives at `/home/pi/scanner/code` and
runs as user `pi`. Adjust paths/user in the unit if your layout
differs. `pi` must be in the `gpio` and `spi` groups.

## 8. Constraints / design choices (do NOT change without confirming)

- **Pings via subprocess `/bin/ping`** — no root, no extra deps. Do
  not switch to `ping3`/raw sockets unless asked.
- **Full repaint per frame** — `luma.core.render.canvas` always pushes
  the whole framebuffer over SPI. Partial updates are not worth the
  complexity at the chosen 1 Hz render cadence.
- **Hardcoded config in Python** — no YAML/JSON loader. The user
  asked for set-and-forget.
- **No persistence** — history is RAM-only and resets on restart.
- **Sequential pings** — fine for a handful of targets. Switch to a
  `ThreadPoolExecutor` only if endpoint count grows or many targets
  routinely time out.
- **Backlight via GPIO PWM** — `device.contrast()` is a no-op on the
  ILI9488 boards we use, so the BL line is driven by software PWM
  through `RPi.GPIO` (`netstatus/backlight.py`). Default pin is
  GPIO18 (hardware-PWM capable, but software PWM is fine here).
  `pi` must be in the `gpio` group for this to work without sudo.
- **Pi 1B perf** — keep the renderer cheap. No animations, no
  per-pixel loops. Stick to PIL primitives + text.

## 9. How to extend

- **New endpoint** → append to `ENDPOINTS` in `config.py`. Done.
- **More history slots** → bump `history_size`. Layout auto-adjusts
  (glyph row is right-aligned).
- **New probe type (e.g. HTTP check)** → add a function in
  `probes.py`, extend `Endpoint` with a `kind` field, and dispatch
  in `Scanner.scan_once()`. Keep the `bool` return contract.
- **Layout tweaks** → edit class constants on `Renderer`
  (`PADDING_X`, `HEADER_*`, `BLOCK_*`, `PIP_RADIUS`).
- **Color theme** → `CONFIG["colors"]`.

## 10. Style rules

- Python 3, type-annotated, KISS/DRY, explicit over implicit.
- Errors in probes/render are logged, never propagated to crash the
  loop. The screen failing closed (FAIL across the board) is the
  expected behaviour if `ping` is missing.
- Logging via stdlib `logging` at INFO; journald captures it under
  systemd.
