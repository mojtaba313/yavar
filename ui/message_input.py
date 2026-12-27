"""Multi-line message input: Enter sends, Shift+Enter adds a new line."""

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
from gi.repository import Gtk, Gdk


class MessageInput(Gtk.Overlay):
    """A growing text view with a placeholder label, styled like the old entry."""

    def __init__(self, placeholder=""):
        super().__init__()
        self.add_css_class("entry-wrap")
        self.set_hexpand(True)
        self._submit = None
        self._placeholder = placeholder

        self.textview = Gtk.TextView()
        self.textview.add_css_class("entry")
        self.textview.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        self.textview.set_accepts_tab(False)
        self.textview.set_direction(Gtk.TextDirection.RTL)
        self.textview.set_hexpand(True)

        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroll.set_propagate_natural_height(True)
        scroll.set_max_content_height(120)
        scroll.set_hexpand(True)
        scroll.set_halign(Gtk.Align.FILL)
        scroll.set_child(self.textview)
        self.set_child(scroll)

        self.placeholder_label = Gtk.Label(label=placeholder)
        self.placeholder_label.add_css_class("entry-placeholder")
        self.placeholder_label.set_direction(Gtk.TextDirection.RTL)
        self.placeholder_label.set_halign(Gtk.Align.START)
        self.placeholder_label.set_valign(Gtk.Align.START)
        self.placeholder_label.set_xalign(0.0)
        self.placeholder_label.set_margin_end(4)
        self.placeholder_label.set_can_target(False)
        self.placeholder_label.set_hexpand(False)
        self.add_overlay(self.placeholder_label)

        self.textview.get_buffer().connect("changed", self._on_changed)

        keys = Gtk.EventControllerKey()
        keys.connect("key-pressed", self._on_key_pressed)
        self.textview.add_controller(keys)

        self._update_placeholder()

    def connect_activate(self, callback):
        self._submit = callback

    def grab_focus(self):
        self.textview.grab_focus()

    def set_direction(self, direction):
        self.textview.set_direction(direction)

    def set_placeholder_text(self, text):
        self._placeholder = text
        self.placeholder_label.set_label(text)

    def set_sensitive(self, sensitive):
        super().set_sensitive(sensitive)
        self.textview.set_sensitive(sensitive)

    def get_text(self):
        buf = self.textview.get_buffer()
        return buf.get_text(buf.get_start_iter(), buf.get_end_iter(), False)

    def set_text(self, text):
        self.textview.get_buffer().set_text(text)

    def _on_changed(self, _buffer):
        self._update_placeholder()

    def _update_placeholder(self):
        self.placeholder_label.set_visible(not self.get_text())

    def _on_key_pressed(self, _controller, keyval, _keycode, state):
        if keyval not in (Gdk.KEY_Return, Gdk.KEY_KP_Enter):
            return False
        if state & Gdk.ModifierType.SHIFT_MASK:
            return False
        if self._submit is not None:
            self._submit()
        return True
