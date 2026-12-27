"""Custom drawn widgets for Yavar.

`Orb` is a small Cairo-drawn gradient orb with a soft glow and a friendly
robot face. It is used as the brand avatar in the header, the welcome hero
and beside assistant messages. Cairo gives us shapes and gradients that
plain CSS cannot express.
"""

import math

import cairo
import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Gtk


class Orb(Gtk.DrawingArea):
    """A glowing violet orb with a simple robot face, drawn with Cairo."""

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
        hl.add_color_stop_rgba(0.0, 1.0, 1.0, 1.0, 0.44)
        hl.add_color_stop_rgba(1.0, 1.0, 1.0, 1.0, 0.0)
        cr.set_source(hl)
        cr.arc(cx, cy, r * 0.95, 0, 2 * math.pi)
        cr.fill()

        # Thin light rim.
        cr.set_source_rgba(1.0, 1.0, 1.0, 0.18)
        cr.set_line_width(1.0)
        cr.arc(cx, cy, r - 0.5, 0, 2 * math.pi)
        cr.stroke()

        # Robot head.
        hw = r * 1.08
        hh = r * 0.86
        hx = cx - hw / 2.0
        hy = cy - hh / 2.0 + r * 0.06

        cr.save()
        _rounded_rect(cr, hx, hy, hw, hh, r * 0.28)
        head = cairo.LinearGradient(cx, hy, cx, hy + hh)
        head.add_color_stop_rgb(0.0, 1.0, 1.0, 1.0)
        head.add_color_stop_rgb(1.0, 0.80, 0.76, 1.0)
        cr.set_source(head)
        cr.fill_preserve()
        cr.set_source_rgba(1.0, 1.0, 1.0, 0.55)
        cr.set_line_width(max(1.0, r * 0.035))
        cr.stroke()
        cr.restore()

        # Antenna.
        antenna_top = hy - r * 0.24
        cr.set_source_rgba(0.90, 0.88, 1.0, 0.95)
        cr.set_line_width(max(1.2, r * 0.07))
        cr.move_to(cx, hy)
        cr.line_to(cx, antenna_top)
        cr.stroke()
        cr.arc(cx, antenna_top - r * 0.05, r * 0.085, 0, 2 * math.pi)
        cr.fill()

        # Eyes.
        eye_r = r * 0.115
        eye_y = cy + r * 0.02
        cr.set_source_rgb(0.22, 0.16, 0.55)
        for sign in (-1, 1):
            cr.arc(cx + sign * r * 0.25, eye_y, eye_r, 0, 2 * math.pi)
            cr.fill()

        # Small smile.
        if r >= 10:
            cr.set_source_rgb(0.22, 0.16, 0.55)
            cr.set_line_width(max(1.0, r * 0.065))
            cr.set_line_cap(cairo.LINE_CAP_ROUND)
            cr.arc(cx, cy + r * 0.15, r * 0.17, 0.18 * math.pi, 0.82 * math.pi)
            cr.stroke()


def _rounded_rect(cr, x, y, w, h, radius):
    """Trace a rounded rectangle path."""
    r = min(radius, w / 2.0, h / 2.0)
    cr.new_sub_path()
    cr.arc(x + w - r, y + r, r, -math.pi / 2.0, 0)
    cr.arc(x + w - r, y + h - r, r, 0, math.pi / 2.0)
    cr.arc(x + r, y + h - r, r, math.pi / 2.0, math.pi)
    cr.arc(x + r, y + r, r, math.pi, 3 * math.pi / 2.0)
    cr.close_path()
