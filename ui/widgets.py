"""Custom drawn widgets for Yavar.

`Orb` is a small Cairo-drawn gradient orb with a soft glow and a sparkle.
It is used as the brand avatar in the header and as the welcome hero.
Cairo gives us shapes and gradients that plain CSS cannot express.
"""

import math

import cairo
import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Gtk


class Orb(Gtk.DrawingArea):
    """A glowing violet orb with a four-point sparkle, drawn with Cairo."""

    def __init__(self, size=96):
        super().__init__()
        self.set_content_width(size)
        self.set_content_height(size)
        self.set_halign(Gtk.Align.CENTER)
        self.set_valign(Gtk.Align.CENTER)
        self.set_can_target(False)
        self.set_draw_func(self._draw)

    def _draw(self, area, cr, width, height):
        cx, cy = width / 2.0, height / 2.0
        r = min(width, height) / 2.0 - 2.0

        # Outer glow.
        glow = cairo.RadialGradient(cx, cy, r * 0.55, cx, cy, r * 1.20)
        glow.add_color_stop_rgba(0.0, 0.55, 0.46, 1.0, 0.38)
        glow.add_color_stop_rgba(1.0, 0.55, 0.46, 1.0, 0.0)
        cr.set_source(glow)
        cr.arc(cx, cy, r * 1.20, 0, 2 * math.pi)
        cr.fill()

        # Main orb with a radial, lit-from-top-left gradient.
        body = cairo.RadialGradient(
            cx - r * 0.35, cy - r * 0.40, r * 0.08,
            cx, cy, r,
        )
        body.add_color_stop_rgb(0.00, 0.70, 0.62, 1.00)
        body.add_color_stop_rgb(0.50, 0.48, 0.38, 0.98)
        body.add_color_stop_rgb(1.00, 0.26, 0.18, 0.65)
        cr.set_source(body)
        cr.arc(cx, cy, r, 0, 2 * math.pi)
        cr.fill()

        # Soft highlight on the top-left.
        hl = cairo.RadialGradient(
            cx - r * 0.40, cy - r * 0.45, 0,
            cx - r * 0.40, cy - r * 0.45, r * 0.80,
        )
        hl.add_color_stop_rgba(0.0, 1.0, 1.0, 1.0, 0.50)
        hl.add_color_stop_rgba(1.0, 1.0, 1.0, 1.0, 0.0)
        cr.set_source(hl)
        cr.arc(cx, cy, r * 0.95, 0, 2 * math.pi)
        cr.fill()

        # Thin light rim.
        cr.set_source_rgba(1.0, 1.0, 1.0, 0.18)
        cr.set_line_width(1.0)
        cr.arc(cx, cy, r - 0.5, 0, 2 * math.pi)
        cr.stroke()

        # Center sparkle.
        cr.set_source_rgba(1.0, 1.0, 1.0, 0.92)
        self._sparkle(cr, cx, cy, r * 0.42)
        cr.fill()

        # Small secondary sparkle, top-right.
        cr.set_source_rgba(1.0, 1.0, 1.0, 0.7)
        self._sparkle(cr, cx + r * 0.34, cy - r * 0.34, r * 0.16)
        cr.fill()

    @staticmethod
    def _sparkle(cr, cx, cy, r):
        """Trace a four-point sparkle with curved sides."""
        k = 0.18
        cr.move_to(cx, cy - r)
        cr.curve_to(cx, cy - r * k, cx + r * k, cy, cx + r, cy)
        cr.curve_to(cx + r * k, cy, cx, cy + r * k, cx, cy + r)
        cr.curve_to(cx, cy + r * k, cx - r * k, cy, cx - r, cy)
        cr.curve_to(cx - r * k, cy, cx, cy - r * k, cx, cy - r)
        cr.close_path()
