"""GTK4 + Libadwaita main window for Yavar.

This module wires the window pieces together. It does not know how replies
are made: it calls Responder objects passed in from outside.
"""

import threading
from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Gtk, Gdk, GLib, Adw

from ui.widgets import Orb
from ui.chat_view import ChatView
from ui.empty_state import build_empty_state
from ui.settings_view import SettingsView
from ui.sidebar import Sidebar
from core.config import Config
from core.conversations import ConversationStore
from core.responder import Responder
from core.commands import CommandHandler


STYLE_CSS = Path(__file__).with_name("style.css")


class ChatWindow(Adw.ApplicationWindow):
    """Main chat window, styled as a floating side panel."""

    def __init__(self, app, responder=None, storage=None, config=None):
        super().__init__(application=app)
        self.config = config if config is not None else Config()
        self.store = ConversationStore()
        self.responders = {}
        if responder is not None:
            responder.config = self.config
        self.messages = []
        self.current_chat_id = None
        self._busy = False
        self.commands = CommandHandler(self)

        self.set_title("Yavar")
        self.set_decorated(False)
        self.set_resizable(False)
        self.set_default_size(470, 1030)
        self.set_size_request(470, 1030)
        self.add_css_class("yavar")

        provider = Gtk.CssProvider()
        provider.load_from_path(str(STYLE_CSS))
        display = Gdk.Display.get_default()
        Gtk.StyleContext.add_provider_for_display(
            display, provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
        )

        self.toasts = Adw.ToastOverlay()
        self.set_content(self.toasts)

        main_area = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        main_area.set_hexpand(True)
        main_area.add_css_class("root")

        self.sidebar = Sidebar(self)
        self.sidebar.set_halign(Gtk.Align.START)
        self.sidebar.set_valign(Gtk.Align.FILL)
        self.sidebar.set_visible(False)

        overlay = Gtk.Overlay()
        overlay.set_child(main_area)
        overlay.add_overlay(self.sidebar)
        self.toasts.set_child(overlay)

        main_area.append(self._build_header())

        self.stack = Gtk.Stack()
        self.stack.set_vexpand(True)
        self.stack.set_hexpand(True)
        self.stack.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
        self.stack.set_transition_duration(220)

        self.chat_view = ChatView(self)
        self.settings_view = SettingsView(self)
        self.stack.add_named(build_empty_state(self._on_suggestion), "empty")
        self.stack.add_named(self.chat_view.widget, "chat")
        self.stack.add_named(self.settings_view, "settings")
        self.stack.set_visible_child_name("empty")
        main_area.append(self.stack)

        main_area.append(self._build_bottom())

        self._install_shortcuts()
        self._switch_chat(self.store.main_id)
        self.entry.grab_focus()

    # ------------------------------------------------------------------
    # Layout pieces
    # ------------------------------------------------------------------
    def _build_header(self):
        header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        header.add_css_class("header")
        header.set_hexpand(True)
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

        sidebar_btn = Gtk.Button()
        sidebar_btn.add_css_class("icon-btn")
        sidebar_btn.set_tooltip_text("نوار کناری")
        sidebar_btn.set_child(Gtk.Image.new_from_icon_name("sidebar-show-symbolic"))
        sidebar_btn.connect("clicked", lambda *_: self._toggle_sidebar())
        header.append(sidebar_btn)

        settings_btn = Gtk.Button()
        settings_btn.add_css_class("icon-btn")
        settings_btn.set_tooltip_text("تنظیمات")
        settings_btn.set_child(Gtk.Image.new_from_icon_name("emblem-system-symbolic"))
        settings_btn.connect("clicked", lambda *_: self.stack.set_visible_child_name("settings"))
        header.append(settings_btn)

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

        self.send_btn = Gtk.Button()
        self.send_btn.add_css_class("send-btn")
        self.send_btn.set_tooltip_text("ارسال")
        self.send_btn.set_child(Gtk.Image.new_from_icon_name("go-up-symbolic"))
        self.send_btn.connect("clicked", self._on_send)
        input_container.append(self.send_btn)

        bottom.append(input_container)
        hint = Gtk.Label(label="Enter برای ارسال  \u00b7  Ctrl+L برای پاک کردن")
        hint.add_css_class("hint")
        hint.set_direction(Gtk.TextDirection.RTL)
        hint.set_halign(Gtk.Align.CENTER)
        bottom.append(hint)
        return bottom

    # ------------------------------------------------------------------
    # Sidebar and chat switching
    # ------------------------------------------------------------------
    def _toggle_sidebar(self):
        self.sidebar.toggle()

    def _refresh_sidebar(self):
        self.sidebar.refresh()

    def _get_responder(self, chat_id):
        if chat_id not in self.responders:
            self.responders[chat_id] = Responder(self.config)
        return self.responders[chat_id]

    def _switch_chat(self, chat_id):
        if self.current_chat_id:
            self.store.save_messages(self.current_chat_id, self.messages)
        if not self.store.get(chat_id):
            return
        self.current_chat_id = chat_id
        loaded = self.store.load_messages(chat_id)
        self.responder = self._get_responder(chat_id)
        self.messages = []
        self.chat_view.render(loaded)
        if self.messages:
            self.stack.set_visible_child_name("chat")
        else:
            self.stack.set_visible_child_name("empty")
        self._refresh_sidebar()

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
    def _on_send(self, *_):
        message = self.entry.get_text().strip()
        if not message:
            return
        self._send_message(message)

    def _on_suggestion(self, _button, prompt):
        self._send_message(prompt)

    def _send_message(self, message):
        if self._busy:
            return
        self.entry.set_text("")
        self.chat_view.add_message("user", message)
        self._set_busy(True)
        if self.current_chat_id == self.store.main_id and message.startswith("/"):
            threading.Thread(target=self._run_command, args=(message,), daemon=True).start()
        else:
            threading.Thread(target=self._fetch_reply, args=(message,), daemon=True).start()

    def _run_command(self, message):
        try:
            result = self.commands.execute(message)
        except Exception as e:  # noqa: BLE001
            result = f"Error: {e}"
        GLib.idle_add(self._finish_command, result)

    def _finish_command(self, result):
        self.chat_view.add_message("assistant", result)
        self._set_busy(False)
        return False

    def _fetch_reply(self, message):
        started = threading.Event()
        GLib.idle_add(self.chat_view.start_stream, started)
        started.wait()
        for kind, payload in self.responder.get_response_stream(message):
            if kind == "chunk":
                GLib.idle_add(self.chat_view.append_stream_chunk, payload)
            elif kind in ("replace", "error"):
                GLib.idle_add(self.chat_view.set_stream_text, payload)
            elif kind == "done":
                GLib.idle_add(self._finish_stream, payload)

    def _finish_stream(self, reply):
        self.chat_view.finish_stream(reply)
        self._set_busy(False)
        return False

    def _set_busy(self, busy):
        self._busy = busy
        self.entry.set_sensitive(not busy)
        self.send_btn.set_sensitive(not busy)

    def _on_clear(self, *_):
        self.chat_view.clear_messages()
        self.messages = []
        self.store.save_messages(self.current_chat_id, [])
        self.responder.clear()
        self.stack.set_visible_child_name("empty")
        toast = Adw.Toast.new("گفتگو پاک شد")
        toast.set_timeout(2)
        self.toasts.add_toast(toast)
