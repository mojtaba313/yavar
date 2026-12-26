"""Chat history view: message bubbles and streaming replies."""

import datetime

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Pango

gi.require_version("Adw", "1")
from gi.repository import Gtk, GLib

from ui.widgets import Orb


def is_rtl(text):
    """Return True when the text is mostly Persian/Arabic script."""
    rtl = sum(1 for ch in text if "\u0600" <= ch <= "\u06ff")
    latin = sum(1 for ch in text.lower() if "a" <= ch <= "z")
    return rtl > 0 and rtl >= latin


class ChatView:
    def __init__(self, owner):
        self.owner = owner
        self._stream_label = None
        self._stream_row = None
        self._stream_text = ""

        self.scroll = Gtk.ScrolledWindow()
        self.scroll.add_css_class("history-scroll")
        self.scroll.set_vexpand(True)
        self.scroll.set_hexpand(True)
        self.scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)

        self.messages_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.messages_box.add_css_class("messages")
        self.messages_box.set_valign(Gtk.Align.START)
        self.messages_box.set_hexpand(False)
        self.scroll.set_child(self.messages_box)

    @property
    def widget(self):
        return self.scroll

    def clear_messages(self):
        child = self.messages_box.get_first_child()
        while child is not None:
            nxt = child.get_next_sibling()
            self.messages_box.remove(child)
            child = nxt

    def render(self, messages):
        self.clear_messages()
        for item in messages:
            self.add_message(
                item.get("role", "assistant"),
                item.get("text", ""),
                timestamp=item.get("time"),
                persist=False,
            )

    def add_message(self, role, text, timestamp=None, persist=True):
        owner = self.owner
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        row.add_css_class("message-row")
        row.add_css_class(role)

        if role == "user":
            row.set_halign(Gtk.Align.END)
        else:
            row.set_halign(Gtk.Align.START)
            row.append(Orb(28))

        bubble = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        bubble.add_css_class("bubble")
        bubble.add_css_class(role)
        bubble.set_hexpand(False)
        bubble.set_size_request(300, -1)

        label = Gtk.Label(label=text)
        label.add_css_class("message-text")
        label.set_wrap(True)
        label.set_wrap_mode(Pango.WrapMode.WORD_CHAR)
        label.set_xalign(0.0)
        label.set_selectable(True)
        label.set_max_width_chars(28)
        label.set_hexpand(False)
        direction = Gtk.TextDirection.RTL if is_rtl(text) else Gtk.TextDirection.LTR
        label.set_direction(direction)
        bubble.append(label)

        if timestamp is None:
            timestamp = datetime.datetime.now().strftime("%H:%M")
        ts = Gtk.Label(label=timestamp)
        ts.add_css_class("timestamp")
        ts.set_xalign(0.0)
        ts.set_direction(direction)
        bubble.append(ts)

        row.append(bubble)
        self.messages_box.append(row)

        owner.messages.append({"role": role, "text": text, "time": timestamp})
        if persist and owner.current_chat_id:
            owner.store.save_messages(owner.current_chat_id, owner.messages)

        if owner.stack.get_visible_child_name() != "chat":
            owner.stack.set_visible_child_name("chat")
        GLib.idle_add(self.scroll_to_bottom)

    def scroll_to_bottom(self):
        adj = self.scroll.get_vadjustment()
        adj.set_value(adj.get_upper() - adj.get_page_size())
        return False

    def start_stream(self, started=None):
        owner = self.owner
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        row.add_css_class("message-row")
        row.add_css_class("assistant")
        row.set_halign(Gtk.Align.START)
        row.append(Orb(28))

        bubble = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        bubble.add_css_class("bubble")
        bubble.add_css_class("assistant")
        bubble.set_hexpand(False)
        bubble.set_size_request(300, -1)

        label = Gtk.Label(label="…")
        label.add_css_class("message-text")
        label.set_wrap(True)
        label.set_wrap_mode(Pango.WrapMode.WORD_CHAR)
        label.set_xalign(0.0)
        label.set_selectable(True)
        label.set_max_width_chars(28)
        label.set_hexpand(False)
        bubble.append(label)

        row.append(bubble)
        self.messages_box.append(row)
        self._stream_row = row
        self._stream_label = label
        self._stream_text = ""
        GLib.idle_add(self.scroll_to_bottom)
        if started is not None:
            started.set()

    def append_stream_chunk(self, chunk):
        if not self._stream_label or not chunk:
            return
        self._stream_text += chunk
        self._stream_label.set_label(self._stream_text or "…")
        GLib.idle_add(self.scroll_to_bottom)

    def set_stream_text(self, text):
        if self._stream_label:
            self._stream_text = text or ""
            self._stream_label.set_label(self._stream_text or "…")

    def finish_stream(self, reply):
        owner = self.owner
        if self._stream_label:
            self._stream_label.set_label(reply)
        timestamp = datetime.datetime.now().strftime("%H:%M")
        owner.messages.append({"role": "assistant", "text": reply, "time": timestamp})
        if owner.current_chat_id:
            owner.store.save_messages(owner.current_chat_id, owner.messages)
        self._stream_label = None
        self._stream_row = None
