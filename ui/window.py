"""GTK4 + Libadwaita chat window for Yavar.

This module only builds and runs the UI. It does not know how replies are
made: it calls a Responder object passed in from outside.
"""

import datetime
from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
gi.require_version("Adw", "1")

from gi.repository import Gtk, Gdk, GLib, Adw

from ui.widgets import Orb
from core.storage import ChatStorage


# Path to the stylesheet next to this file.
STYLE_CSS = Path(__file__).with_name("style.css")

# Quick prompts shown on the empty state. Clicking one sends it.
SUGGESTIONS = [
    "برای پروژه‌ام ایده بده",
    "یک تابع پایتون بنویس",
    "این متن را خلاصه کن",
    "به انگلیسی ترجمه کن",
]


def _is_rtl(text):
    """Return True when the text is mostly Persian/Arabic script."""
    rtl = sum(1 for ch in text if "\u0600" <= ch <= "\u06ff")
    latin = sum(1 for ch in text.lower() if "a" <= ch <= "z")
    return rtl > 0 and rtl >= latin


class ChatWindow(Adw.ApplicationWindow):
    """Main chat window, styled as a floating side panel."""

    def __init__(self, app, responder, storage=None):
        super().__init__(application=app)
        self.responder = responder
        self.storage = storage if storage is not None else ChatStorage()
        self.messages = []
        self.set_title("Yavar")

        # Frameless side panel like the DMS notepad: no system title bar.
        self.set_decorated(False)
        self.set_default_size(470, 1030)
        self.add_css_class("yavar")

        # Apply the panel stylesheet.
        provider = Gtk.CssProvider()
        provider.load_from_path(str(STYLE_CSS))
        display = Gdk.Display.get_default()
        Gtk.StyleContext.add_provider_for_display(
            display, provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
        )

        # Toast overlay lets us show short feedback (e.g. "chat cleared").
        self.toasts = Adw.ToastOverlay()
        self.set_content(self.toasts)

        # Root vertical layout: header, body, bottom bar.
        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        root.add_css_class("root")
        self.toasts.set_child(root)

        root.append(self._build_header())

        # Body: switch between the welcome screen and the chat history.
        self.stack = Gtk.Stack()
        self.stack.set_vexpand(True)
        self.stack.set_hexpand(True)
        self.stack.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
        self.stack.set_transition_duration(220)

        self.stack.add_named(self._build_empty_state(), "empty")
        self.stack.add_named(self._build_history(), "chat")
        self.stack.set_visible_child_name("empty")
        root.append(self.stack)

        root.append(self._build_bottom())

        self._install_shortcuts()

        # Restore any saved chat history.
        self._restore_history()

        # Keep focus on the entry.
        self.entry.grab_focus()

    # ------------------------------------------------------------------
    # Layout pieces
    # ------------------------------------------------------------------
    def _build_header(self):
        header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        header.add_css_class("header")

        header.append(Orb(40))

        title_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
        title_box.set_hexpand(True)
        title = Gtk.Label(label="یاور")
        title.add_css_class("title")
        title.set_xalign(0.0)
        subtitle = Gtk.Label(label="دستیار هوشمند شما")
        subtitle.add_css_class("subtitle")
        subtitle.set_xalign(0.0)
        title_box.append(title)
        title_box.append(subtitle)
        header.append(title_box)

        clear_btn = Gtk.Button()
        clear_btn.add_css_class("icon-btn")
        clear_btn.set_tooltip_text("پاک کردن گفتگو")
        clear_btn.set_child(Gtk.Image.new_from_icon_name("edit-clear-all-symbolic"))
        clear_btn.connect("clicked", self._on_clear)
        header.append(clear_btn)

        close_btn = Gtk.Button()
        close_btn.add_css_class("icon-btn")
        close_btn.set_tooltip_text("بستن")
        close_btn.set_child(Gtk.Image.new_from_icon_name("window-close-symbolic"))
        close_btn.connect("clicked", lambda *_: self.get_application().quit())
        header.append(close_btn)

        return header

    def _build_empty_state(self):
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
            chip.add_css_class("chip")
            chip.set_direction(Gtk.TextDirection.RTL)
            chip.connect("clicked", self._on_suggestion, prompt)
            chips.append(chip)
        box.append(chips)

        return box

    def _build_history(self):
        self.scroll = Gtk.ScrolledWindow()
        self.scroll.add_css_class("history-scroll")
        self.scroll.set_vexpand(True)
        self.scroll.set_hexpand(True)
        self.scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)

        self.messages_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.messages_box.add_css_class("messages")
        self.messages_box.set_valign(Gtk.Align.START)

        self.scroll.set_child(self.messages_box)
        return self.scroll

    def _build_bottom(self):
        bottom = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        bottom.add_css_class("bottom")

        input_container = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        input_container.add_css_class("input-container")
        input_container.set_hexpand(True)

        self.entry = Gtk.Entry()
        self.entry.add_css_class("entry")
        self.entry.set_hexpand(True)
        self.entry.set_placeholder_text("پیام خود را بنویسید…")
        self.entry.set_direction(Gtk.TextDirection.RTL)
        self.entry.connect("activate", self._on_send)
        input_container.append(self.entry)

        send_btn = Gtk.Button()
        send_btn.add_css_class("send-btn")
        send_btn.set_tooltip_text("ارسال")
        send_btn.set_child(Gtk.Image.new_from_icon_name("go-up-symbolic"))
        send_btn.connect("clicked", self._on_send)
        input_container.append(send_btn)

        bottom.append(input_container)

        hint = Gtk.Label(label="Enter برای ارسال  \u00b7  Ctrl+L برای پاک کردن")
        hint.add_css_class("hint")
        hint.set_direction(Gtk.TextDirection.RTL)
        hint.set_halign(Gtk.Align.CENTER)
        bottom.append(hint)

        return bottom

    # ------------------------------------------------------------------
    # Shortcuts
    # ------------------------------------------------------------------
    def _install_shortcuts(self):
        controller = Gtk.ShortcutController()
        controller.set_scope(Gtk.ShortcutScope.GLOBAL)

        for trigger, callback in (
            ("<Control>l", self._shortcut_clear),
            ("<Control>q", self._shortcut_quit),
            ("Escape", self._shortcut_hide),
        ):
            shortcut = Gtk.Shortcut.new(
                Gtk.ShortcutTrigger.parse_string(trigger),
                Gtk.CallbackAction.new(callback),
            )
            controller.add_shortcut(shortcut)

        self.add_controller(controller)

    def _shortcut_clear(self, *_):
        self._on_clear()
        return True

    def _shortcut_quit(self, *_):
        self.get_application().quit()
        return True

    def _shortcut_hide(self, *_):
        self.set_visible(False)
        return True

    # ------------------------------------------------------------------
    # Chat logic
    # ------------------------------------------------------------------
    def _add_message(self, role, text, timestamp=None, persist=True):
        """Append a chat bubble for the given role ('user' or 'assistant')."""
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

        label = Gtk.Label(label=text)
        label.add_css_class("message-text")
        label.set_wrap(True)
        label.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        label.set_xalign(0.0)
        label.set_selectable(True)
        label.set_max_width_chars(32)
        text_direction = (
            Gtk.TextDirection.RTL if _is_rtl(text) else Gtk.TextDirection.LTR
        )
        label.set_direction(text_direction)
        bubble.append(label)

        if timestamp is None:
            timestamp = datetime.datetime.now().strftime("%H:%M")
        ts = Gtk.Label(label=timestamp)
        ts.add_css_class("timestamp")
        ts.set_xalign(0.0)
        ts.set_direction(text_direction)
        bubble.append(ts)

        row.append(bubble)
        self.messages_box.append(row)

        # Track the message in memory and persist it (unless restoring).
        self.messages.append({"role": role, "text": text, "time": timestamp})
        if persist:
            self.storage.save(self.messages)

        # Show the chat history page once the first message arrives.
        if self.stack.get_visible_child_name() != "chat":
            self.stack.set_visible_child_name("chat")

        GLib.idle_add(self._scroll_to_bottom)

    def _scroll_to_bottom(self):
        adj = self.scroll.get_vadjustment()
        adj.set_value(adj.get_upper() - adj.get_page_size())
        return False

    def _restore_history(self):
        """Load saved messages from disk and render them."""
        for item in self.storage.load():
            text = item.get("text", "")
            if not text:
                continue
            self._add_message(
                item.get("role", "assistant"),
                text,
                timestamp=item.get("time"),
                persist=False,
            )

    def _on_send(self, *_):
        message = self.entry.get_text().strip()
        if not message:
            return
        self._send_message(message)

    def _on_suggestion(self, _button, prompt):
        self._send_message(prompt)

    def _send_message(self, message):
        self.entry.set_text("")
        self._add_message("user", message)
        # Get reply from the responder (UI does not decide the reply).
        reply = self.responder.get_response(message)
        self._add_message("assistant", reply)

    def _on_clear(self, *_):
        child = self.messages_box.get_first_child()
        while child is not None:
            nxt = child.get_next_sibling()
            self.messages_box.remove(child)
            child = nxt
        self.messages = []
        self.storage.clear()
        self.stack.set_visible_child_name("empty")

        toast = Adw.Toast.new("گفتگو پاک شد")
        toast.set_timeout(2)
        self.toasts.add_toast(toast)
