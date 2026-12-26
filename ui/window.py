"""GTK4 + Libadwaita chat window for Yavar.

This module only builds and runs the UI. It does not know how replies are
made: it calls a Responder object passed in from outside.
"""

import datetime
from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Pango
gi.require_version("Gdk", "4.0")
gi.require_version("Adw", "1")

from gi.repository import Gtk, Gdk, GLib, Adw

import threading

from ui.widgets import Orb
from core.config import Config, DEFAULT_SYSTEM_PROMPT, DEFAULT_FALLBACK_PROMPT
from core.storage import ChatStorage
from core.conversations import ConversationStore
from core.responder import Responder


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

    def __init__(self, app, responder=None, storage=None, config=None):
        super().__init__(application=app)
        self.config = config if config is not None else Config()
        self.store = ConversationStore()
        self.responders = {}
        if responder is not None:
            responder.config = self.config
        self.messages = []
        self.current_chat_id = None
        self._stream_label = None
        self._stream_row = None
        self._stream_text = ""
        self._busy = False
        self.set_title("Yavar")

        # Frameless side panel like the DMS notepad: no system title bar.
        self.set_decorated(False)
        self.set_resizable(False)
        self.set_default_size(470, 1030)
        self.set_size_request(470, 1030)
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

        # Main area fills the window; sidebar is a drawer overlay.
        main_area = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        main_area.set_hexpand(True)
        main_area.add_css_class("root")

        self.sidebar = self._build_sidebar()
        self.sidebar.set_halign(Gtk.Align.START)
        self.sidebar.set_valign(Gtk.Align.FILL)
        self.sidebar.set_visible(False)

        overlay = Gtk.Overlay()
        overlay.set_child(main_area)
        overlay.add_overlay(self.sidebar)
        self.toasts.set_child(overlay)

        main_area.append(self._build_header())

        # Body: switch between the welcome screen and the chat history.
        self.stack = Gtk.Stack()
        self.stack.set_vexpand(True)
        self.stack.set_hexpand(True)
        self.stack.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
        self.stack.set_transition_duration(220)

        self.stack.add_named(self._build_empty_state(), "empty")
        self.stack.add_named(self._build_history(), "chat")
        self.stack.add_named(self._build_settings(), "settings")
        self.stack.set_visible_child_name("empty")
        main_area.append(self.stack)

        main_area.append(self._build_bottom())

        self._install_shortcuts()

        # Load the main conversation.
        self._switch_chat(self.store.main_id)

        # Keep focus on the entry.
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
        self.messages_box.set_hexpand(False)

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

    def _build_settings(self):
        page = Adw.PreferencesPage()
        page.set_title("تنظیمات")
        page.set_icon_name("emblem-system-symbolic")
        page.set_hexpand(False)
        page.set_size_request(430, -1)

        # Back button row at top.
        back_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        back_box.set_margin_start(12)
        back_box.set_margin_top(12)
        back = Gtk.Button()
        back.add_css_class("icon-btn")
        back.set_child(Gtk.Image.new_from_icon_name("go-previous-symbolic"))
        back.connect("clicked", lambda *_: self._settings_back())
        back_box.append(back)
        # Wrap page + back button in a vertical box.
        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        outer.set_hexpand(False)
        outer.append(back_box)
        outer.append(page)

        # Provider group.
        group = Adw.PreferencesGroup()
        group.set_title("ارائه‌دهنده")
        page.add(group)

        self.provider_row = Adw.ComboRow()
        self.provider_row.set_title("Provider")
        model_list = Gtk.StringList.new(["محلی (Ollama)", "API (OpenAI-compatible)"])
        self.provider_row.set_model(model_list)
        if self.config.provider == "ollama":
            self.provider_row.set_selected(0)
        else:
            self.provider_row.set_selected(1)
        self.provider_row.connect("notify::selected", lambda *_: self._sync_provider_fields())
        group.add(self.provider_row)

        # Connection group.
        conn_group = Adw.PreferencesGroup()
        conn_group.set_title("اتصال")
        page.add(conn_group)

        self.base_url_row = Adw.EntryRow()
        self.base_url_row.set_title("Base URL")
        self.base_url_row.set_text(self._current_base_url())
        conn_group.add(self.base_url_row)

        self.model_row = Adw.EntryRow()
        self.model_row.set_title("Model")
        self.model_row.set_text(self._current_model())
        conn_group.add(self.model_row)

        self.api_key_row = Adw.EntryRow()
        self.api_key_row.set_title("API key")
        self.api_key_row.set_text(self._current_api_key())
        self.api_key_row.set_show_apply_button(False)
        conn_group.add(self.api_key_row)

        self._sync_provider_fields()

        # Prompts group.
        prompts_group = Adw.PreferencesGroup()
        prompts_group.set_title("Prompts")
        page.add(prompts_group)

        sys_label = Gtk.Label(label="System prompt")
        sys_label.add_css_class("settings-label")
        sys_label.set_xalign(0.0)
        prompts_group.add(sys_label)

        sys_scroll = Gtk.ScrolledWindow()
        sys_scroll.set_min_content_height(240)
        sys_scroll.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        self.system_prompt_view = Gtk.TextView()
        self.system_prompt_view.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        self.system_prompt_view.set_monospace(True)
        buf = self.system_prompt_view.get_buffer()
        buf.set_text(self.config.system_prompt)
        sys_scroll.set_child(self.system_prompt_view)
        prompts_group.add(sys_scroll)

        sys_reset = Gtk.Button(label="Reset")
        sys_reset.add_css_class("chip")
        sys_reset.set_halign(Gtk.Align.END)
        sys_reset.connect("clicked", lambda *_: self._reset_prompt("system"))
        prompts_group.add(sys_reset)

        fb_label = Gtk.Label(label="Fallback prompt")
        fb_label.add_css_class("settings-label")
        fb_label.set_xalign(0.0)
        prompts_group.add(fb_label)

        fb_scroll = Gtk.ScrolledWindow()
        fb_scroll.set_min_content_height(160)
        fb_scroll.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        self.fallback_prompt_view = Gtk.TextView()
        self.fallback_prompt_view.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        self.fallback_prompt_view.set_monospace(True)
        buf2 = self.fallback_prompt_view.get_buffer()
        buf2.set_text(self.config.fallback_prompt)
        fb_scroll.set_child(self.fallback_prompt_view)
        prompts_group.add(fb_scroll)

        fb_reset = Gtk.Button(label="Reset")
        fb_reset.add_css_class("chip")
        fb_reset.set_halign(Gtk.Align.END)
        fb_reset.connect("clicked", lambda *_: self._reset_prompt("fallback"))
        prompts_group.add(fb_reset)

        # Actions group.
        actions = Adw.PreferencesGroup()
        page.add(actions)
        btn_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        btn_box.set_halign(Gtk.Align.END)
        btn_box.set_margin_top(8)
        btn_box.set_margin_bottom(8)
        test_btn = Gtk.Button(label="تست")
        test_btn.add_css_class("chip")
        test_btn.connect("clicked", self._on_test_provider)
        btn_box.append(test_btn)
        save_btn = Gtk.Button(label="ذخیره")
        save_btn.add_css_class("send-btn")
        save_btn.connect("clicked", self._on_save_settings)
        btn_box.append(save_btn)
        actions.add(btn_box)

        self.settings_status = Gtk.Label(label="")
        self.settings_status.add_css_class("settings-status")
        self.settings_status.set_xalign(0.0)
        self.settings_status.set_direction(Gtk.TextDirection.RTL)
        self.settings_status.set_margin_start(12)
        actions.add(self.settings_status)

        return outer

    def _settings_field(self, parent, label, value, password=False):
        lbl = Gtk.Label(label=label)
        lbl.add_css_class("settings-label")
        lbl.set_xalign(0.0)
        parent.append(lbl)
        entry = Gtk.Entry()
        entry.add_css_class("entry")
        entry.add_css_class("settings-entry")
        entry.set_text(value or "")
        if password:
            entry.set_visibility(False)
            entry.set_input_purpose(Gtk.InputPurpose.PASSWORD)
        parent.append(entry)
        return entry

    def _current_base_url(self):
        if self.config.provider == "ollama":
            return self.config.section("ollama").get("base_url", "")
        return self.config.section("openai").get("base_url", "")

    def _current_model(self):
        if self.config.provider == "ollama":
            return self.config.section("ollama").get("model", "")
        return self.config.section("openai").get("model", "")

    def _current_api_key(self):
        if self.config.provider == "ollama":
            return ""
        return self.config.section("openai").get("api_key", "")

    def _sync_provider_fields(self):
        is_api = (self.provider_row.get_selected() == 1)
        self.api_key_row.set_sensitive(is_api)
        if is_api:
            s = self.config.section("openai")
            self.base_url_row.set_text(s.get("base_url", ""))
            self.model_row.set_text(s.get("model", ""))
            self.api_key_row.set_text(s.get("api_key", ""))
        else:
            s = self.config.section("ollama")
            self.base_url_row.set_text(s.get("base_url", ""))
            self.model_row.set_text(s.get("model", ""))
            self.api_key_row.set_text("")

    def _build_sidebar(self):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        box.add_css_class("sidebar")
        box.set_size_request(150, -1)
        box.set_margin_start(6)
        box.set_margin_end(6)
        box.set_margin_top(6)
        box.set_margin_bottom(6)

        title = Gtk.Label(label="چت‌ها")
        title.add_css_class("title")
        title.set_xalign(0.0)
        box.append(title)

        new_btn = Gtk.Button(label="چت جدید")
        new_btn.add_css_class("sidebar-btn")
        new_btn.connect("clicked", lambda *_: self._new_chat())
        box.append(new_btn)

        rename_btn = Gtk.Button(label="تغییر نام")
        rename_btn.add_css_class("sidebar-btn")
        rename_btn.connect("clicked", lambda *_: self._rename_current_chat())
        box.append(rename_btn)

        self.chat_list = Gtk.ListBox()
        self.chat_list.set_selection_mode(Gtk.SelectionMode.SINGLE)
        self.chat_list.connect("row-activated", self._on_chat_selected)
        scroll = Gtk.ScrolledWindow()
        scroll.set_vexpand(True)
        scroll.set_child(self.chat_list)
        box.append(scroll)

        del_btn = Gtk.Button(label="حذف")
        del_btn.add_css_class("sidebar-btn")
        del_btn.connect("clicked", lambda *_: self._delete_current_chat())
        box.append(del_btn)

        self._refresh_sidebar()
        return box

    def _refresh_sidebar(self):
        # Clear list.
        child = self.chat_list.get_first_child()
        while child is not None:
            nxt = child.get_next_sibling()
            self.chat_list.remove(child)
            child = nxt
        for chat in self.store.list_chats():
            row = Gtk.ListBoxRow()
            lbl = Gtk.Label(label=chat["title"])
            lbl.set_xalign(0.0)
            if chat["id"] == self.store.main_id:
                lbl.set_markup("<b>Main</b>")
            row.set_child(lbl)
            row.chat_id = chat["id"]
            self.chat_list.append(row)
        # Select current.
        if self.current_chat_id:
            for row in self._sidebar_rows():
                if getattr(row, "chat_id", None) == self.current_chat_id:
                    self.chat_list.select_row(row)

    def _sidebar_rows(self):
        rows = []
        row = self.chat_list.get_first_child()
        while row is not None:
            rows.append(row)
            row = row.get_next_sibling()
        return rows

    def _on_chat_selected(self, _listbox, row):
        if row is not None and getattr(row, "chat_id", None):
            self._switch_chat(row.chat_id)

    def _get_responder(self, chat_id):
        if chat_id not in self.responders:
            self.responders[chat_id] = Responder(self.config)
        return self.responders[chat_id]

    def _switch_chat(self, chat_id):
        # Save current messages.
        if self.current_chat_id:
            self.store.save_messages(self.current_chat_id, self.messages)
        chat = self.store.get(chat_id)
        if not chat:
            return
        self.current_chat_id = chat_id
        loaded = self.store.load_messages(chat_id)
        self.responder = self._get_responder(chat_id)
        # Clear and render.
        child = self.messages_box.get_first_child()
        while child is not None:
            nxt = child.get_next_sibling()
            self.messages_box.remove(child)
            child = nxt
        self.messages = []
        for item in loaded:
            self._add_message(
                item.get("role", "assistant"),
                item.get("text", ""),
                timestamp=item.get("time"),
                persist=False,
            )
        if self.messages:
            self.stack.set_visible_child_name("chat")
        else:
            self.stack.set_visible_child_name("empty")
        self._refresh_sidebar()

    def _toggle_sidebar(self):
        self.sidebar.set_visible(not self.sidebar.get_visible())

    def _rename_current_chat(self):
        chat = self.store.get(self.current_chat_id)
        if not chat:
            return
        dialog = Adw.MessageDialog.new(self, "تغییر نام چت", None)
        entry = Gtk.Entry()
        entry.set_text(chat["title"])
        dialog.set_extra_child(entry)
        dialog.add_response("cancel", "لغو")
        dialog.add_response("rename", "ذخیره")
        dialog.set_response_appearance("rename", Adw.ResponseAppearance.SUGGESTED)
        dialog.connect("response", lambda d, r: self._finish_rename(chat, entry, r))
        dialog.present()

    def _finish_rename(self, chat, entry, response):
        if response == "rename":
            title = entry.get_text().strip()
            if title:
                self.store.rename_chat(chat["id"], title)
                self._refresh_sidebar()

    def _new_chat(self):
        chat = self.store.create_chat("New chat")
        self._switch_chat(chat["id"])

    def _delete_current_chat(self):
        if self.current_chat_id == self.store.main_id:
            toast = Adw.Toast.new("Cannot delete main chat")
            toast.set_timeout(2)
            self.toasts.add_toast(toast)
            return
        self.store.delete_chat(self.current_chat_id)
        self._switch_chat(self.store.main_id)

    def _settings_back(self):
        # Return to chat if there are messages, else empty.
        if self.messages:
            self.stack.set_visible_child_name("chat")
        else:
            self.stack.set_visible_child_name("empty")

    def _on_save_settings(self, *_):
        is_api = (self.provider_row.get_selected() == 1)
        self.config.provider = "openai" if is_api else "ollama"
        base_url = self.base_url_row.get_text().strip()
        model = self.model_row.get_text().strip()

        sys_buf = self.system_prompt_view.get_buffer()
        sys_text = sys_buf.get_text(sys_buf.get_start_iter(), sys_buf.get_end_iter(), False).strip()
        self.config.system_prompt = sys_text

        fb_buf = self.fallback_prompt_view.get_buffer()
        fb_text = fb_buf.get_text(fb_buf.get_start_iter(), fb_buf.get_end_iter(), False).strip()
        self.config.fallback_prompt = fb_text
        if is_api:
            s = self.config.section("openai")
            s["base_url"] = base_url or s.get("base_url", "")
            s["model"] = model
            s["api_key"] = self.api_key_row.get_text().strip()
        else:
            s = self.config.section("ollama")
            s["base_url"] = base_url or s.get("base_url", "")
            s["model"] = model
        self.config.save()
        self.responder.config = self.config
        self.responder.reload()
        self.settings_status.set_text("ذخیره شد")

    def _reset_prompt(self, which):
        if which == "system":
            buf = self.system_prompt_view.get_buffer()
            buf.set_text(DEFAULT_SYSTEM_PROMPT)
        else:
            buf = self.fallback_prompt_view.get_buffer()
            buf.set_text(DEFAULT_FALLBACK_PROMPT)

    def _on_test_provider(self, *_):
        is_api = (self.provider_row.get_selected() == 1)
        base_url = self.base_url_row.get_text().strip()
        model = self.model_row.get_text().strip()
        if is_api:
            from core.providers import OpenAICompatibleProvider
            prov = OpenAICompatibleProvider(base_url, model, self.api_key_row.get_text().strip())
        else:
            from core.providers import OllamaProvider
            prov = OllamaProvider(base_url, model)
        self.settings_status.set_text("در حال تست…")
        threading.Thread(target=self._run_test, args=(prov,), daemon=True).start()

    def _run_test(self, prov):
        try:
            reply = prov.complete("Say hi in one short sentence.")
        except Exception as e:  # noqa: BLE001
            reply = f"Error: {e}"
        GLib.idle_add(self._show_test_result, reply)

    def _show_test_result(self, reply):
        self.settings_status.set_text(reply[:120])
        return False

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
        if persist and self.current_chat_id:
            self.store.save_messages(self.current_chat_id, self.messages)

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
        if self._busy:
            return
        self.entry.set_text("")
        self._add_message("user", message)
        if self.current_chat_id == self.store.main_id and message.startswith("/"):
            self._set_busy(True)
            threading.Thread(target=self._run_command, args=(message,), daemon=True).start()
            return
        self._set_busy(True)
        threading.Thread(target=self._fetch_reply, args=(message,), daemon=True).start()

    def _run_command(self, message):
        try:
            result = self._execute_command(message)
        except Exception as e:  # noqa: BLE001
            result = f"Error: {e}"
        GLib.idle_add(self._finish_command, result)

    def _finish_command(self, result):
        self._add_message("assistant", result)
        self._set_busy(False)
        return False

    def _find_chat(self, title):
        title = (title or "").strip().lower()
        for chat in self.store.list_chats():
            if chat["title"].lower() == title:
                return chat
        for chat in self.store.list_chats():
            if title in chat["title"].lower():
                return chat
        return None

    def _execute_command(self, message):
        parts = message.strip().split()
        cmd = parts[0].lower() if parts else ""
        if cmd == "/help":
            return ("Commands: /new [title], /list, /switch <title>, "
                    "/delete <title>, /rename <old> <new>, /send <title> <msg>")
        if cmd == "/list":
            return "\n".join(
                ("* " if c["id"] == self.store.main_id else "  ") + c["title"]
                for c in self.store.list_chats()
            )
        if cmd == "/new":
            title = " ".join(parts[1:]) or "New chat"
            chat = self.store.create_chat(title)
            self._switch_chat(chat["id"])
            return f"Created chat: {chat['title']}"
        if cmd == "/switch":
            title = " ".join(parts[1:])
            chat = self._find_chat(title)
            if not chat:
                return f"Chat not found: {title}"
            self._switch_chat(chat["id"])
            return f"Switched to: {chat['title']}"
        if cmd == "/delete":
            title = " ".join(parts[1:])
            chat = self._find_chat(title)
            if not chat:
                return f"Chat not found: {title}"
            if chat["id"] == self.store.main_id:
                return "Cannot delete main chat."
            self.store.delete_chat(chat["id"])
            if self.current_chat_id == chat["id"]:
                self._switch_chat(self.store.main_id)
            else:
                self._refresh_sidebar()
            return f"Deleted chat: {chat['title']}"
        if cmd == "/rename":
            if len(parts) < 3:
                return "Usage: /rename <old> <new>"
            old = parts[1]
            new = " ".join(parts[2:])
            chat = self._find_chat(old)
            if not chat:
                return f"Chat not found: {old}"
            self.store.rename_chat(chat["id"], new)
            self._refresh_sidebar()
            return f"Renamed to: {new}"
        if cmd == "/send":
            if len(parts) < 3:
                return "Usage: /send <title> <message>"
            title = parts[1]
            msg = " ".join(parts[2:])
            chat = self._find_chat(title)
            if not chat:
                return f"Chat not found: {title}"
            r = self._get_responder(chat["id"])
            reply = r.get_response(msg)
            # Save in target chat history.
            target_msgs = self.store.load_messages(chat["id"])
            target_msgs.append({"role": "user", "text": msg, "time": __import__("datetime").datetime.now().strftime("%H:%M")})
            target_msgs.append({"role": "assistant", "text": reply, "time": __import__("datetime").datetime.now().strftime("%H:%M")})
            self.store.save_messages(chat["id"], target_msgs)
            return f"[{chat['title']}] {reply}"
        return "Unknown command. Type /help."

    def _fetch_reply(self, message):
        started = threading.Event()
        GLib.idle_add(self._start_assistant_stream, started)
        started.wait()
        for kind, payload in self.responder.get_response_stream(message):
            if kind == "chunk":
                GLib.idle_add(self._append_stream_chunk, payload)
            elif kind in ("replace", "error"):
                GLib.idle_add(self._set_stream_text, payload)
            elif kind == "done":
                GLib.idle_add(self._finish_stream, payload)

    def _start_assistant_stream(self, started=None):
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
        GLib.idle_add(self._scroll_to_bottom)
        if started is not None:
            started.set()
        return False

    def _append_stream_chunk(self, chunk):
        if not self._stream_label or not chunk:
            return False
        self._stream_text += chunk
        self._stream_label.set_label(self._stream_text or "…")
        GLib.idle_add(self._scroll_to_bottom)
        return False

    def _set_stream_text(self, text):
        if self._stream_label:
            self._stream_text = text or ""
            self._stream_label.set_label(self._stream_text or "…")
        return False

    def _finish_stream(self, reply):
        if self._stream_label:
            self._stream_label.set_label(reply)
        timestamp = datetime.datetime.now().strftime("%H:%M")
        self.messages.append({"role": "assistant", "text": reply, "time": timestamp})
        if self.current_chat_id:
            self.store.save_messages(self.current_chat_id, self.messages)
        self._stream_label = None
        self._stream_row = None
        self._set_busy(False)
        return False

    def _set_busy(self, busy):
        self._busy = busy
        self.entry.set_sensitive(not busy)
        self.send_btn.set_sensitive(not busy)

    def _on_clear(self, *_):
        child = self.messages_box.get_first_child()
        while child is not None:
            nxt = child.get_next_sibling()
            self.messages_box.remove(child)
            child = nxt
        self.messages = []
        self.store.save_messages(self.current_chat_id, [])
        self.responder.clear()
        self.stack.set_visible_child_name("empty")

        toast = Adw.Toast.new("گفتگو پاک شد")
        toast.set_timeout(2)
        self.toasts.add_toast(toast)
