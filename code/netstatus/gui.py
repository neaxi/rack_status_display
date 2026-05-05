"""
LCD renderer.

Pure presentation: takes a snapshot of EndpointState objects plus the
timestamp of the last scan, and paints a frame on a luma.lcd device
via luma.core.render.canvas (PIL.ImageDraw under the hood).

References:
    luma.core canvas:  https://luma-core.readthedocs.io/en/latest/render.html
    luma.lcd ili9488: https://luma-lcd.readthedocs.io/en/latest/api-documentation.html#luma.lcd.device.ili9488
"""
from __future__ import annotations

import logging
from datetime import datetime
from typing import Any, Optional

from luma.core.render import canvas
from PIL import ImageDraw, ImageFont

from .scanner import EndpointState

log = logging.getLogger(__name__)

# Glyphs used for the per-scan history dots. Picked from BMP so any
# decent TTF (DejaVu) will render them.
GLYPH_OK = "\u2713"      # ✓
GLYPH_FAIL = "\u2717"    # ✗
GLYPH_UNKNOWN = "\u00B7"  # ·


class Renderer:
    """
    Stateless-ish: caches loaded fonts, otherwise just draws on demand.
    """

    # Layout constants (all in pixels, portrait 320 wide x 480 tall).
    PADDING_X: int = 8
    HEADER_HEIGHT: int = 28
    HEADER_RULE_Y: int = 30
    HEADER_RULE_THICKNESS: int = 2
    BLOCK_TOP_MARGIN: int = 6   # gap between header rule and first block
    BLOCK_DIVIDER_THICKNESS: int = 1
    PIP_RADIUS: int = 5

    def __init__(self, device: Any, config: dict[str, Any]) -> None:
        self._device = device
        self._cfg: dict[str, Any] = config
        self._colors: dict[str, tuple[int, int, int]] = config["colors"]

        self._font_header = self._load_font(
            config["font_path_bold"], config["font_size_header"]
        )
        self._font_name = self._load_font(
            config["font_path_bold"], config["font_size_name"]
        )
        self._font_status = self._load_font(
            config["font_path_bold"], config["font_size_status"]
        )
        self._font_glyph = self._load_font(
            config["font_path_bold"], config["font_size_glyph"]
        )

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------
    def render(
        self,
        states: list[EndpointState],
        last_scan_at: Optional[datetime],
    ) -> None:
        """Paint a single frame describing the supplied states."""
        try:
            with canvas(self._device) as draw:
                self._draw_header(draw, states, last_scan_at)
                self._draw_blocks(draw, states)
        except Exception as exc:  # noqa: BLE001
            # Never let a draw glitch kill the loop.
            log.exception("render failed: %s", exc)

    def clear(self) -> None:
        """Blank the screen (used on shutdown)."""
        try:
            with canvas(self._device) as draw:
                draw.rectangle(self._device.bounding_box, fill=self._colors["bg"])
        except Exception:  # noqa: BLE001
            log.exception("clear failed")

    # ------------------------------------------------------------------
    # Internals
    # ------------------------------------------------------------------
    @staticmethod
    def _load_font(path: str, size: int):
        """Load a TTF; on failure fall back to PIL's bitmap default."""
        try:
            return ImageFont.truetype(path, size)
        except (OSError, IOError) as exc:
            log.warning("font %s not found (%s); falling back to default", path, exc)
            return ImageFont.load_default()

    @staticmethod
    def _aggregate_status(states: list[EndpointState]) -> Optional[bool]:
        """True=all OK, False=any fail, None=no data yet."""
        rs = [s.last_result for s in states if s.last_result is not None]
        if not rs:
            return None
        return all(rs)

    def _draw_header(
        self,
        draw: ImageDraw.ImageDraw,
        states: list[EndpointState],
        last_scan_at: Optional[datetime],
    ) -> None:
        w, _ = self._device.size
        fg = self._colors["fg"]
        muted = self._colors["muted"]

        # Aggregate health pip (left side).
        text_x = self.PADDING_X
        if self._cfg.get("show_aggregate_pip", True):
            agg = self._aggregate_status(states)
            pip_color = (
                self._colors["unknown"] if agg is None
                else self._colors["ok"] if agg
                else self._colors["fail"]
            )
            cy = self.HEADER_HEIGHT // 2
            cx = self.PADDING_X + self.PIP_RADIUS
            draw.ellipse(
                (cx - self.PIP_RADIUS, cy - self.PIP_RADIUS,
                 cx + self.PIP_RADIUS, cy + self.PIP_RADIUS),
                fill=pip_color,
            )
            text_x = cx + self.PIP_RADIUS + 6

        # Timestamp text.
        if last_scan_at is None:
            text = "Last scan: --"
            color = muted
        else:
            text = f"Last scan: {last_scan_at:%Y-%m-%d %H:%M:%S}"
            color = fg
        draw.text((text_x, 4), text, font=self._font_header, fill=color)

        # White rule under the header.
        draw.rectangle(
            (0, self.HEADER_RULE_Y,
             w - 1, self.HEADER_RULE_Y + self.HEADER_RULE_THICKNESS - 1),
            fill=self._colors["header_rule"],
        )

    def _draw_blocks(
        self,
        draw: ImageDraw.ImageDraw,
        states: list[EndpointState],
    ) -> None:
        if not states:
            return

        w, h = self._device.size
        top = self.HEADER_RULE_Y + self.HEADER_RULE_THICKNESS + self.BLOCK_TOP_MARGIN
        avail = h - top
        # Cap visible endpoints so each block has room for two text rows.
        min_block_h = 56
        max_visible = max(1, avail // min_block_h)
        visible = states[:max_visible]
        block_h = avail // len(visible)

        for idx, st in enumerate(visible):
            y0 = top + idx * block_h
            self._draw_endpoint_block(draw, st, y0, block_h, w)
            # Divider at the bottom of each block (skip after the last one).
            if idx < len(visible) - 1:
                y_div = y0 + block_h - self.BLOCK_DIVIDER_THICKNESS
                draw.line(
                    (self.PADDING_X, y_div, w - self.PADDING_X, y_div),
                    fill=self._colors["divider"],
                    width=self.BLOCK_DIVIDER_THICKNESS,
                )

        # If we had to truncate, hint at it.
        truncated = len(states) - len(visible)
        if truncated > 0:
            msg = f"+{truncated} more"
            tw = draw.textlength(msg, font=self._font_status)
            draw.text(
                (w - self.PADDING_X - tw, h - self._cfg["font_size_status"] - 2),
                msg,
                font=self._font_status,
                fill=self._colors["muted"],
            )

    def _draw_endpoint_block(
        self,
        draw: ImageDraw.ImageDraw,
        state: EndpointState,
        y0: int,
        block_h: int,
        w: int,
    ) -> None:
        fg = self._colors["fg"]
        muted = self._colors["muted"]

        # Row 1: name (left), status text (right).
        name_y = y0 + 2
        draw.text(
            (self.PADDING_X, name_y),
            state.endpoint.name,
            font=self._font_name,
            fill=fg,
        )

        last = state.last_result
        if last is None:
            status_text, status_color = "...", muted
        elif last:
            status_text, status_color = "OK", self._colors["ok"]
        else:
            status_text, status_color = "FAIL", self._colors["fail"]
        sw = draw.textlength(status_text, font=self._font_status)
        draw.text(
            (w - self.PADDING_X - sw, name_y + 2),
            status_text,
            font=self._font_status,
            fill=status_color,
        )

        # Row 2: history glyphs.
        glyph_y = y0 + self._cfg["font_size_name"] + 6
        target_text = state.endpoint.target
        # Show the target on the second row, left side, in muted color
        # (helps distinguish endpoints with similar names).
        draw.text(
            (self.PADDING_X, glyph_y),
            target_text,
            font=self._font_status,
            fill=muted,
        )

        self._draw_history(
            draw,
            state,
            right_x=w - self.PADDING_X,
            y=glyph_y - 2,
        )

    def _draw_history(
        self,
        draw: ImageDraw.ImageDraw,
        state: EndpointState,
        right_x: int,
        y: int,
    ) -> None:
        """
        Draw history glyphs right-aligned. Oldest on the left, newest
        on the right. Missing slots are rendered as muted dots so the
        widget always has constant width.
        """
        size = self._cfg["history_size"]
        # Pad with None on the left for missing samples.
        pad_count = size - len(state.history)
        items: list[Optional[bool]] = [None] * pad_count + list(state.history)

        glyph_w = self._cfg["font_size_glyph"]
        spacing = 4
        total_w = size * glyph_w + (size - 1) * spacing
        x = right_x - total_w

        for v in items:
            if v is None:
                glyph, color = GLYPH_UNKNOWN, self._colors["unknown"]
            elif v:
                glyph, color = GLYPH_OK, self._colors["ok"]
            else:
                glyph, color = GLYPH_FAIL, self._colors["fail"]
            draw.text((x, y), glyph, font=self._font_glyph, fill=color)
            x += glyph_w + spacing
