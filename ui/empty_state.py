"""Welcome screen shown before the first message."""

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Gtk

from ui.widgets import Orb

SUGGESTIONS = [
    "برای پروژه‌ام ایده بده",
    "یک تابع پایتون بنویس",
    "این متن را خلاصه کن",
    "به انگلیسی ترجمه کن",
]


def build_empty_state(on_suggestion):
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
    box.add_css_class("empty-state")
    box.set_halign(Gtk.Align.FILL)
    box.set_valign(Gtk.Align.CENTER)
    box.set_margin_start(28)
    box.set_margin_end(28)

    box.append(Orb(104))

    title = Gtk.Label(label="سلام! من یاور هستم")
    title.add_css_class("empty-title")
    title.set_direction(Gtk.TextDirection.RTL)
    title.set_margin_top(8)
    box.append(title)

    sub = Gtk.Label(label="چطور می‌توانم امروز به شما کمک کنم؟")
    sub.add_css_class("empty-sub")
    sub.set_direction(Gtk.TextDirection.RTL)
    box.append(sub)

    chips = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
    chips.add_css_class("chips")
    chips.set_halign(Gtk.Align.CENTER)
    chips.set_valign(Gtk.Align.CENTER)
    for prompt in SUGGESTIONS:
        chip = Gtk.Button(label=prompt)
        chip.add_css_class("prompt-chip")
        chip.set_direction(Gtk.TextDirection.RTL)
        chip.connect("clicked", on_suggestion, prompt)
        chips.append(chip)
    box.append(chips)

    return box
