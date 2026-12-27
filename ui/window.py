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
from gi.repository import Gtk, Gdk, GLib, Adw, Pango

from ui.widgets import Orb
from ui.chat_view import ChatView
from ui.empty_state import build_empty_state
from ui.settings_view import SettingsView
from ui.sidebar import Sidebar
from ui.message_input import MessageInput
from core.config import Config
from core.conversations import ConversationStore
from core.responder import Responder
from core.commands import CommandHandler


STYLE_CSS = Path(__file__).with_name("style.css")
MAX_ATTACHMENT_BYTES = 128 * 1024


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
        self._cancel_event = None
        self._attachments = []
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

        self.scrim = Gtk.Box()
        self.scrim.add_css_class("scrim")
        self.scrim.set_hexpand(True)
        self.scrim.set_vexpand(True)
        self.scrim.set_visible(False)
        self.scrim.set_can_target(True)
        scrim_click = Gtk.GestureClick()
        scrim_click.connect("pressed", lambda *_: self._close_sidebar())
        self.scrim.add_controller(scrim_click)

        overlay = Gtk.Overlay()
        overlay.set_child(main_area)
        overlay.add_overlay(self.scrim)
        overlay.add_overlay(self.sidebar)
        self.toasts.set_child(overlay)

        main_area.append(self._build_header())
        main_area.append(self._build_selection_bar())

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
        self.connect("show", lambda *_: GLib.idle_add(lambda: self.entry.grab_focus() or False))

    # ------------------------------------------------------------------
    # Layout pieces
    # ------------------------------------------------------------------
    def _build_header(self):
        header = Gtk.CenterBox()
        header.add_css_class("header")
        header.set_hexpand(True)

        sidebar_btn = Gtk.Button()
        sidebar_btn.add_css_class("icon-btn")
        sidebar_btn.set_tooltip_text("گفتگوها")
        sidebar_btn.set_child(Gtk.Image.new_from_icon_name("open-menu-symbolic"))
        sidebar_btn.connect("clicked", lambda *_: self._toggle_sidebar())
        header.set_start_widget(sidebar_btn)

        brand = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        brand.set_halign(Gtk.Align.CENTER)
        brand.set_valign(Gtk.Align.CENTER)
        brand.append(Orb(40))

        brand_text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        brand_text.set_valign(Gtk.Align.CENTER)
        title = Gtk.Label(label="یاور")
        title.add_css_class("app-title")
        title.set_halign(Gtk.Align.CENTER)
        subtitle = Gtk.Label(label="همیشه کنار تو")
        subtitle.add_css_class("app-subtitle")
        subtitle.set_halign(Gtk.Align.CENTER)
        brand_text.append(title)
        brand_text.append(subtitle)
        brand.append(brand_text)
        header.set_center_widget(brand)

        settings_btn = Gtk.Button()
        settings_btn.add_css_class("icon-btn")
        settings_btn.set_tooltip_text("تنظیمات")
        settings_btn.set_child(Gtk.Image.new_from_icon_name("emblem-system-symbolic"))
        settings_btn.connect("clicked", lambda *_: self._open_settings())
        header.set_end_widget(settings_btn)

        return header

    def _build_selection_bar(self):
        bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        bar.add_css_class("selection-bar")

        self.selection_label = Gtk.Label(label="پیامی انتخاب نشده")
        self.selection_label.add_css_class("selection-label")
        self.selection_label.set_xalign(0.0)
        self.selection_label.set_hexpand(True)
        bar.append(self.selection_label)

        self.selection_all_btn = self._selection_button("همه", self._on_select_all)
        bar.append(self.selection_all_btn)
        self.selection_copy_btn = self._selection_button("کپی", self._on_copy_selected)
        bar.append(self.selection_copy_btn)
        self.selection_delete_btn = self._selection_button(
            "حذف", self._on_delete_selected, destructive=True
        )
        bar.append(self.selection_delete_btn)
        self.selection_cancel_btn = self._selection_button(
            "لغو", lambda *_: self.chat_view.exit_selection_mode()
        )
        bar.append(self.selection_cancel_btn)

        self.selection_revealer = Gtk.Revealer()
        self.selection_revealer.set_transition_type(
            Gtk.RevealerTransitionType.SLIDE_DOWN
        )
        self.selection_revealer.set_transition_duration(160)
        self.selection_revealer.set_reveal_child(False)
        self.selection_revealer.set_child(bar)
        return self.selection_revealer

    def _selection_button(self, label, callback, destructive=False):
        button = Gtk.Button(label=label)
        button.add_css_class("selection-btn")
        if destructive:
            button.add_css_class("destructive")
        button.connect("clicked", callback)
        return button

    def _build_bottom(self):
        bottom = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        bottom.add_css_class("bottom")

        self.attach_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self.attach_box.add_css_class("attach-box")
        self.attach_box.set_visible(False)
        bottom.append(self.attach_box)

        input_container = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        input_container.add_css_class("input-container")
        input_container.set_hexpand(True)

        self.attach_btn = Gtk.Button()
        self.attach_btn.add_css_class("icon-btn")
        self.attach_btn.add_css_class("attach-btn")
        self.attach_btn.set_tooltip_text("پیوست فایل متنی")
        self.attach_btn.set_child(Gtk.Image.new_from_icon_name("mail-attachment-symbolic"))
        self.attach_btn.connect("clicked", lambda *_: self._on_attach())
        input_container.append(self.attach_btn)

        self.entry = MessageInput("پیامت را بنویس…")
        self.entry.connect_activate(self._on_send_or_stop)
        input_container.append(self.entry)

        self.send_btn = Gtk.Button()
        self.send_btn.add_css_class("send-btn")
        self.send_btn.set_tooltip_text("ارسال")
        send_icon = Gtk.Image.new_from_icon_name("mail-send-symbolic")
        send_icon.set_pixel_size(16)
        self.send_btn.set_child(send_icon)
        self.send_btn.set_size_request(64, 40)
        self.send_btn.connect("clicked", lambda *_: self._on_send_or_stop())
        input_container.append(self.send_btn)

        bottom.append(input_container)

        hint_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=5)
        hint_box.add_css_class("hint-box")
        hint_box.set_halign(Gtk.Align.CENTER)
        hint_icon = Gtk.Image.new_from_icon_name("input-keyboard-symbolic")
        hint_icon.add_css_class("hint-icon")
        hint = Gtk.Label(label="Enter ارسال · Shift+Enter خط جدید")
        hint.add_css_class("hint")
        hint_box.append(hint_icon)
        hint_box.append(hint)
        bottom.append(hint_box)
        return bottom

    # ------------------------------------------------------------------
    # Sidebar and navigation
    # ------------------------------------------------------------------
    def _toggle_sidebar(self):
        show = not self.sidebar.get_visible()
        if show:
            self.sidebar.refresh()
        self.sidebar.set_visible(show)
        self.scrim.set_visible(show)

    def _close_sidebar(self):
        self.sidebar.set_visible(False)
        self.scrim.set_visible(False)
        self.entry.grab_focus()

    def _open_settings(self, *_):
        if self.chat_view.selection_mode:
            self.chat_view.exit_selection_mode()
        self._close_sidebar()
        self.stack.set_visible_child_name("settings")

    def _go_back_from_settings(self):
        self.stack.set_visible_child_name("chat" if self.messages else "empty")
        self.entry.grab_focus()

    def _refresh_sidebar(self):
        self.sidebar.refresh()

    def _get_responder(self, chat_id):
        if chat_id not in self.responders:
            self.responders[chat_id] = Responder(self.config)
        return self.responders[chat_id]

    def _current_provider_name(self):
        return self.config.provider

    def _current_model_name(self):
        name = self.config.provider
        try:
            return self.config.section(name).get("model", "")
        except Exception:
            return ""

    def _switch_chat(self, chat_id):
        if self._busy:
            return
        if self.chat_view.selection_mode:
            self.chat_view.exit_selection_mode()
        if self.current_chat_id:
            self.store.save_messages(self.current_chat_id, self.messages)
        if not self.store.get(chat_id):
            return
        self.current_chat_id = chat_id
        loaded = self.store.load_messages(chat_id)
        self.responder = self._get_responder(chat_id)
        self.responder.sync_history(loaded)
        self.messages = []
        self.chat_view.render(loaded)
        if self.messages:
            self.stack.set_visible_child_name("chat")
        else:
            self.stack.set_visible_child_name("empty")
        self._refresh_sidebar()
        self.entry.grab_focus()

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
        if self.chat_view.selection_mode:
            self.chat_view.exit_selection_mode()
            return True
        if self.stack.get_visible_child_name() == "settings":
            self._go_back_from_settings()
            return True
        if self.sidebar.get_visible():
            self._close_sidebar()
            return True
        self.set_visible(False)
        return True

    # ------------------------------------------------------------------
    # Alerts and clipboard
    # ------------------------------------------------------------------
    def _toast(self, text, timeout=2):
        toast = Adw.Toast.new(text)
        toast.set_timeout(timeout)
        self.toasts.add_toast(toast)

    def _copy_text(self, text, toast_text="کپی شد"):
        clipboard = Gdk.Display.get_default().get_clipboard()
        clipboard.set(text or "")
        self._toast(toast_text)

    def _copy_all(self):
        if not self.messages:
            self._toast("پیامی برای کپی وجود ندارد")
            return
        parts = []
        for item in self.messages:
            who = "کاربر" if item.get("role") == "user" else "یاور"
            when = item.get("time")
            head = f"{who} ({when}):" if when else f"{who}:"
            parts.append(f"{head}\n{item.get('text', '')}")
        self._copy_text("\n\n".join(parts), toast_text="کل گفتگو کپی شد")

    # ------------------------------------------------------------------
    # Selection bar callbacks
    # ------------------------------------------------------------------
    def _on_selection_changed(self):
        if not self.chat_view.selection_mode:
            self.selection_revealer.set_reveal_child(False)
            return
        count = self.chat_view.selected_count()
        self.selection_label.set_text(
            f"{count} پیام انتخاب شده" if count else "پیامی انتخاب نشده"
        )
        self.selection_copy_btn.set_sensitive(count > 0)
        self.selection_delete_btn.set_sensitive(count > 0)
        self.selection_revealer.set_reveal_child(True)

    def _on_select_all(self, *_):
        self.chat_view.select_all()

    def _on_copy_selected(self, *_):
        self.chat_view.copy_selected()

    def _on_delete_selected(self, *_):
        self.chat_view.delete_selected()

    # ------------------------------------------------------------------
    # Attachments
    # ------------------------------------------------------------------
    def _on_attach(self):
        dialog = Gtk.FileDialog.new()
        dialog.set_title("انتخاب فایل متنی")
        dialog.set_modal(True)
        dialog.open(self, None, self._on_file_selected)

    def _on_file_selected(self, dialog, result, *_args):
        try:
            gfile = dialog.open_finish(result)
        except GLib.Error:
            return
        if gfile is None:
            return
        try:
            _ok, data, _etag = gfile.load_contents(None)
        except GLib.Error:
            self._toast("خواندن فایل ممکن نشد")
            return
        if len(data) > MAX_ATTACHMENT_BYTES:
            self._toast("فایل بزرگ‌تر از ۱۲۸ کیلوبایت است")
            return
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError:
            self._toast("فقط فایل متنی UTF-8 پشتیبانی می‌شود")
            return
        name = gfile.get_basename() or "file.txt"
        self._attachments.append({"name": name, "content": text})
        self._rebuild_attachments()

    def _rebuild_attachments(self):
        child = self.attach_box.get_first_child()
        while child is not None:
            nxt = child.get_next_sibling()
            self.attach_box.remove(child)
            child = nxt
        for i, att in enumerate(self._attachments):
            chip = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            chip.add_css_class("attach-chip")
            label = Gtk.Label(label=f"📎 {att['name']}")
            label.set_ellipsize(Pango.EllipsizeMode.END)
            label.set_hexpand(True)
            label.set_xalign(0.0)
            chip.append(label)
            remove = Gtk.Button()
            remove.add_css_class("icon-btn")
            remove.add_css_class("attach-remove")
            remove.set_child(Gtk.Image.new_from_icon_name("window-close-symbolic"))
            remove.set_tooltip_text("حذف پیوست")
            remove.connect("clicked", lambda _b, idx=i: self._remove_attachment(idx))
            chip.append(remove)
            self.attach_box.append(chip)
        self.attach_box.set_visible(bool(self._attachments))

    def _remove_attachment(self, index):
        if 0 <= index < len(self._attachments):
            del self._attachments[index]
        self._rebuild_attachments()

    def _clear_attachments(self):
        self._attachments = []
        self._rebuild_attachments()

    # ------------------------------------------------------------------
    # Chat logic
    # ------------------------------------------------------------------
    def _on_send(self, *_):
        if self._busy:
            return
        typed = self.entry.get_text().strip()
        if not typed and not self._attachments:
            return
        if not self._attachments:
            self._send_message(typed)
            return

        names = "، ".join(att["name"] for att in self._attachments)
        blocks = []
        for att in self._attachments:
            blocks.append(
                f"[فایل پیوست: {att['name']}]\n```\n{att['content']}\n```"
            )
        content = "\n\n".join(blocks)
        if typed:
            content += "\n\n" + typed
        display = f"📎 {names}" + (f"\n{typed}" if typed else "")
        self.entry.set_text("")
        self._clear_attachments()
        self._send_message(display, content=content)

    def _on_send_or_stop(self, *_):
        if self._busy:
            if self._cancel_event is not None:
                self._cancel_event.set()
                self.send_btn.set_sensitive(False)
            return
        self._on_send()

    def _on_suggestion(self, _button, prompt):
        self._send_message(prompt)

    def _send_message(self, message, content=None):
        if self._busy:
            return
        self.entry.set_text("")
        self.chat_view.add_message("user", message, content=content)
        self._set_busy(True)
        is_command = (
            content is None
            and self.current_chat_id == self.store.main_id
            and message.startswith("/")
        )
        if is_command:
            threading.Thread(target=self._run_command, args=(message,), daemon=True).start()
        else:
            request = message if content is None else content
            threading.Thread(target=self._fetch_reply, args=(request,), daemon=True).start()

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
        cancel = threading.Event()
        self._cancel_event = cancel
        started = threading.Event()
        GLib.idle_add(self.chat_view.start_stream, started)
        started.wait()

        gen = self.responder.get_response_stream(message)
        try:
            for kind, payload in gen:
                if cancel.is_set():
                    break
                if kind == "chunk":
                    GLib.idle_add(self.chat_view.append_stream_chunk, payload)
                elif kind in ("replace", "error"):
                    GLib.idle_add(self.chat_view.set_stream_text, payload)
                elif kind == "done":
                    GLib.idle_add(self._finish_stream, payload)
        finally:
            if cancel.is_set():
                try:
                    gen.close()
                except Exception:  # noqa: BLE001
                    pass
        if cancel.is_set():
            GLib.idle_add(self._finish_cancel)

    def _finish_stream(self, reply):
        self.chat_view.finish_stream(reply)
        self._set_busy(False)
        return False

    def _finish_cancel(self):
        self.chat_view.cancel_stream()
        self.responder.sync_history(self.messages)
        self._set_busy(False)
        self._toast("پاسخ متوقف شد")
        return False

    def _set_busy(self, busy):
        self._busy = busy
        self.entry.set_sensitive(not busy)
        self.attach_btn.set_sensitive(not busy)
        self.send_btn.set_sensitive(True)
        if busy:
            stop_icon = Gtk.Image.new_from_icon_name("media-playback-stop-symbolic")
            stop_icon.set_pixel_size(16)
            self.send_btn.set_child(stop_icon)
            self.send_btn.set_tooltip_text("توقف پاسخ")
        else:
            send_icon = Gtk.Image.new_from_icon_name("mail-send-symbolic")
            send_icon.set_pixel_size(16)
            self.send_btn.set_child(send_icon)
            self.send_btn.set_tooltip_text("ارسال")
            self._cancel_event = None
            self.entry.grab_focus()
        if hasattr(self, "chat_view"):
            self.chat_view.refresh_actions()

    # ------------------------------------------------------------------
    # Regenerate and delete
    # ------------------------------------------------------------------
    def _regenerate_last(self):
        if self._busy or not self.messages:
            return
        last_idx = len(self.messages) - 1
        last = self.messages[last_idx]
        if last.get("role") != "assistant":
            return
        prev_idx = last_idx - 1
        if prev_idx < 0 or self.messages[prev_idx].get("role") != "user":
            self._toast("پیام کاربر برای تولید مجدد پیدا نشد")
            return
        prev = self.messages[prev_idx]
        request_text = prev.get("content", prev.get("text", ""))

        del self.messages[last_idx:]
        self.chat_view.remove_indices([last_idx])
        self.store.save_messages(self.current_chat_id, self.messages)
        self.responder.sync_history(self.messages[:-1])
        self._set_busy(True)
        self.stack.set_visible_child_name("chat")
        threading.Thread(
            target=self._fetch_reply, args=(request_text,), daemon=True
        ).start()

    def _delete_messages(self, indices):
        if self._busy:
            self._toast("تا پایان پاسخ صبر کنید")
            return
        indices = sorted(
            {i for i in indices if 0 <= i < len(self.messages)}
        )
        if not indices:
            return
        if len(indices) > 1:
            self._confirm_delete(indices)
            return
        self._do_delete(indices)

    def _confirm_delete(self, indices):
        dialog = Adw.MessageDialog.new(
            self,
            "حذف پیام‌ها",
            f"{len(indices)} پیام انتخاب‌شده حذف شود؟",
        )
        dialog.add_response("cancel", "لغو")
        dialog.add_response("delete", "حذف")
        dialog.set_response_appearance("delete", Adw.ResponseAppearance.DESTRUCTIVE)
        dialog.set_default_response("cancel")
        dialog.set_close_response("cancel")

        def done(_dialog, response):
            if response == "delete":
                self._do_delete(indices)

        dialog.connect("response", done)
        dialog.present()

    def _do_delete(self, indices):
        count = len(indices)
        for i in reversed(indices):
            if 0 <= i < len(self.messages):
                del self.messages[i]
        self.chat_view.remove_indices(indices)
        self.store.save_messages(self.current_chat_id, self.messages)
        self.responder.sync_history(self.messages)
        if self.chat_view.selection_mode:
            self.chat_view.exit_selection_mode()
        self.chat_view.refresh_actions()
        if not self.messages:
            self.stack.set_visible_child_name("empty")
        self._toast("پیام حذف شد" if count == 1 else f"{count} پیام حذف شد")

    def _on_clear(self, *_):
        if self._busy:
            self._toast("تا پایان پاسخ صبر کنید")
            return
        if self.chat_view.selection_mode:
            self.chat_view.exit_selection_mode()
        self.chat_view.clear_messages()
        self.messages = []
        self.store.save_messages(self.current_chat_id, [])
        self.responder.clear()
        self.stack.set_visible_child_name("empty")
        self._toast("گفتگو پاک شد")
        self.entry.grab_focus()
