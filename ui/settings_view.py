"""Settings page: provider, connection, prompts, and test/save actions."""

import threading

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Gtk, GLib, Adw

from core.prompts import DEFAULT_SYSTEM_PROMPT, DEFAULT_FALLBACK_PROMPT


class SettingsView(Gtk.Box):
    def __init__(self, owner):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.owner = owner
        self.set_hexpand(False)
        self._build()

    def _build(self):
        owner = self.owner
        page = Adw.PreferencesPage()
        page.set_title("تنظیمات")
        page.set_icon_name("emblem-system-symbolic")
        page.set_hexpand(False)
        page.set_size_request(430, -1)

        back_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        back_box.set_margin_start(12)
        back_box.set_margin_top(12)
        back = Gtk.Button()
        back.add_css_class("icon-btn")
        back.set_child(Gtk.Image.new_from_icon_name("go-previous-symbolic"))
        back.connect("clicked", lambda *_: self._settings_back())
        back_box.append(back)
        self.append(back_box)
        self.append(page)

        group = Adw.PreferencesGroup()
        group.set_title("ارائه‌دهنده")
        page.add(group)

        self.provider_row = Adw.ComboRow()
        self.provider_row.set_title("Provider")
        model_list = Gtk.StringList.new(["محلی (Ollama)", "API (OpenAI-compatible)"])
        self.provider_row.set_model(model_list)
        if owner.config.provider == "ollama":
            self.provider_row.set_selected(0)
        else:
            self.provider_row.set_selected(1)
        self.provider_row.connect("notify::selected", lambda *_: self._sync_provider_fields())
        group.add(self.provider_row)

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
        self.system_prompt_view.get_buffer().set_text(owner.config.system_prompt)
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
        self.fallback_prompt_view.get_buffer().set_text(owner.config.fallback_prompt)
        fb_scroll.set_child(self.fallback_prompt_view)
        prompts_group.add(fb_scroll)

        fb_reset = Gtk.Button(label="Reset")
        fb_reset.add_css_class("chip")
        fb_reset.set_halign(Gtk.Align.END)
        fb_reset.connect("clicked", lambda *_: self._reset_prompt("fallback"))
        prompts_group.add(fb_reset)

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

    def _current_base_url(self):
        cfg = self.owner.config
        if cfg.provider == "ollama":
            return cfg.section("ollama").get("base_url", "")
        return cfg.section("openai").get("base_url", "")

    def _current_model(self):
        cfg = self.owner.config
        if cfg.provider == "ollama":
            return cfg.section("ollama").get("model", "")
        return cfg.section("openai").get("model", "")

    def _current_api_key(self):
        cfg = self.owner.config
        if cfg.provider == "ollama":
            return ""
        return cfg.section("openai").get("api_key", "")

    def _sync_provider_fields(self):
        is_api = (self.provider_row.get_selected() == 1)
        self.api_key_row.set_sensitive(is_api)
        cfg = self.owner.config
        if is_api:
            s = cfg.section("openai")
            self.base_url_row.set_text(s.get("base_url", ""))
            self.model_row.set_text(s.get("model", ""))
            self.api_key_row.set_text(s.get("api_key", ""))
        else:
            s = cfg.section("ollama")
            self.base_url_row.set_text(s.get("base_url", ""))
            self.model_row.set_text(s.get("model", ""))
            self.api_key_row.set_text("")

    def _settings_back(self):
        owner = self.owner
        if owner.messages:
            owner.stack.set_visible_child_name("chat")
        else:
            owner.stack.set_visible_child_name("empty")

    def _on_save_settings(self, *_):
        owner = self.owner
        is_api = (self.provider_row.get_selected() == 1)
        owner.config.provider = "openai" if is_api else "ollama"
        base_url = self.base_url_row.get_text().strip()
        model = self.model_row.get_text().strip()

        sys_buf = self.system_prompt_view.get_buffer()
        sys_text = sys_buf.get_text(sys_buf.get_start_iter(), sys_buf.get_end_iter(), False).strip()
        owner.config.system_prompt = sys_text

        fb_buf = self.fallback_prompt_view.get_buffer()
        fb_text = fb_buf.get_text(fb_buf.get_start_iter(), fb_buf.get_end_iter(), False).strip()
        owner.config.fallback_prompt = fb_text

        if is_api:
            s = owner.config.section("openai")
            s["base_url"] = base_url or s.get("base_url", "")
            s["model"] = model
            s["api_key"] = self.api_key_row.get_text().strip()
        else:
            s = owner.config.section("ollama")
            s["base_url"] = base_url or s.get("base_url", "")
            s["model"] = model
        owner.config.save()
        owner.responder.config = owner.config
        owner.responder.reload()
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
