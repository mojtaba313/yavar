"""Chat history view: message bubbles, streaming replies and selection."""

import datetime

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Gtk, GLib

from ui.message_row import MessageRow


class ChatView:
    def __init__(self, owner):
        self.owner = owner
        self.rows = []
        self.selection_mode = False
        self._stream_row = None
        self._stream_text = ""

        self.scroll = Gtk.ScrolledWindow()
        self.scroll.add_css_class("history-scroll")
        self.scroll.set_vexpand(True)
        self.scroll.set_hexpand(True)
        self.scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)

        self.messages_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        self.messages_box.add_css_class("messages")
        self.messages_box.set_valign(Gtk.Align.START)
        self.messages_box.set_hexpand(False)
        self.scroll.set_child(self.messages_box)

    @property
    def widget(self):
        return self.scroll

    # ------------------------------------------------------------------
    # Rendering and persistence
    # ------------------------------------------------------------------
    def clear_messages(self):
        self._stream_row = None
        self._stream_text = ""
        for row in self.rows:
            row.close_menu()
        self.rows = []
        child = self.messages_box.get_first_child()
        while child is not None:
            nxt = child.get_next_sibling()
            self.messages_box.remove(child)
            child = nxt

    def render(self, messages):
        if self.selection_mode:
            self.exit_selection_mode()
        self.clear_messages()
        self.owner.messages.clear()
        for item in messages:
            self.add_message(
                item.get("role", "assistant"),
                item.get("text", ""),
                timestamp=item.get("time"),
                persist=False,
                content=item.get("content"),
                scroll=False,
                provider=item.get("provider"),
                model=item.get("model"),
            )
        self.refresh_actions()
        GLib.idle_add(self.scroll_to_bottom)

    def _next_time(self):
        return datetime.datetime.now().strftime("%H:%M")

    def add_message(self, role, text, timestamp=None, persist=True,
                    content=None, scroll=True, provider=None, model=None):
        if timestamp is None:
            timestamp = self._next_time()
        if provider is None:
            provider = self.owner.config.provider
        if model is None:
            try:
                model = self.owner.config.section(provider).get("model", "")
            except Exception:
                model = ""
        msg = {"role": role, "text": text, "time": timestamp,
               "provider": provider, "model": model}
        if content is not None and content != text:
            msg["content"] = content

        row = MessageRow(
            self,
            role,
            text,
            timestamp=timestamp,
            index=len(self.rows),
            provider=provider,
            model=model,
        )
        self.rows.append(row)
        self.messages_box.append(row)
        self.owner.messages.append(msg)

        if self.selection_mode:
            row.set_selection_mode(True)
        if persist and self.owner.current_chat_id:
            self.owner.store.save_messages(self.owner.current_chat_id, self.owner.messages)
        if self.owner.stack.get_visible_child_name() != "chat":
            self.owner.stack.set_visible_child_name("chat")
        self.refresh_actions()
        if scroll:
            GLib.idle_add(self.scroll_to_bottom)
        return row

    def remove_indices(self, indices):
        for index in sorted(set(indices), reverse=True):
            if 0 <= index < len(self.rows):
                row = self.rows.pop(index)
                row.close_menu()
                self.messages_box.remove(row)
        for i, row in enumerate(self.rows):
            row.index = i
        if self._stream_row is not None:
            self._stream_row.index = len(self.rows)
        self.refresh_actions()

    def refresh_actions(self):
        editable = not self.owner._busy
        last = self.rows[-1] if self.rows else None
        can_regenerate = bool(
            editable
            and last is not None
            and last.role == "assistant"
            and not last.streaming
        )
        for row in self.rows:
            row.update_actions(
                can_regenerate and row is last,
                editable=editable,
            )

    def scroll_to_bottom(self):
        adj = self.scroll.get_vadjustment()
        adj.set_value(adj.get_upper() - adj.get_page_size())
        return False

    # ------------------------------------------------------------------
    # Streaming
    # ------------------------------------------------------------------
    def start_stream(self, started=None):
        row = MessageRow(
            self,
            "assistant",
            "…",
            timestamp=None,
            index=len(self.rows),
            streaming=True,
            provider=self.owner.config.provider,
            model=self.owner._current_model_name(),
        )
        self.rows.append(row)
        self.messages_box.append(row)
        self._stream_row = row
        self._stream_text = ""
        self.refresh_actions()
        GLib.idle_add(self.scroll_to_bottom)
        if started is not None:
            started.set()

    def append_stream_chunk(self, chunk):
        if self._stream_row is None or not chunk:
            return
        self._stream_text += chunk
        self._stream_row.set_text(self._stream_text or "…")
        GLib.idle_add(self.scroll_to_bottom)

    def set_stream_text(self, text):
        if self._stream_row is not None:
            self._stream_text = text or ""
            self._stream_row.set_text(self._stream_text or "…")

    def finish_stream(self, reply):
        self._remove_stream_row()
        self.add_message("assistant", reply)

    def cancel_stream(self):
        self._remove_stream_row()
        self.refresh_actions()

    def _remove_stream_row(self):
        if self._stream_row is None:
            return
        try:
            self.rows.remove(self._stream_row)
        except ValueError:
            pass
        self.messages_box.remove(self._stream_row)
        self._stream_row = None
        self._stream_text = ""
        for i, row in enumerate(self.rows):
            row.index = i

    # ------------------------------------------------------------------
    # Selection mode
    # ------------------------------------------------------------------
    def enter_selection_mode(self, row=None):
        if self.owner._busy:
            self.owner._toast("تا پایان پاسخ صبر کنید")
            return
        self.selection_mode = True
        for item in self.rows:
            item.close_menu()
            item.set_selection_mode(True)
        if row is not None:
            row.set_selected(True)
        self.notify_selection_changed()

    def exit_selection_mode(self):
        if not self.selection_mode:
            return
        self.selection_mode = False
        for row in self.rows:
            row.set_selection_mode(False)
        self.owner._on_selection_changed()

    def notify_selection_changed(self):
        self.owner._on_selection_changed()

    def on_row_checked(self, _row, _active):
        self.notify_selection_changed()

    def selected_indices(self):
        return [i for i, row in enumerate(self.rows) if row.check.get_active()]

    def selected_count(self):
        return len(self.selected_indices())

    def select_all(self):
        for row in self.rows:
            row.set_selected(True)
        self.notify_selection_changed()

    def copy_selected(self):
        indices = self.selected_indices()
        if not indices:
            return
        texts = [self.owner.messages[i]["text"] for i in indices]
        label = "پیام کپی شد" if len(texts) == 1 else f"{len(texts)} پیام کپی شد"
        self.owner._copy_text("\n\n".join(texts), toast_text=label)

    def delete_selected(self):
        indices = self.selected_indices()
        if not indices:
            return
        self.owner._delete_messages(indices)

    def request_delete(self, row):
        self.owner._delete_messages([row.index])
