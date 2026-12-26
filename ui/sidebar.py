"""Sidebar drawer with the conversation list."""

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Gtk, Adw


class Sidebar(Gtk.Box):
    def __init__(self, owner):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.owner = owner
        self.add_css_class("sidebar")
        self.set_size_request(150, -1)
        self.set_margin_start(6)
        self.set_margin_end(6)
        self.set_margin_top(6)
        self.set_margin_bottom(6)

        title = Gtk.Label(label="چت‌ها")
        title.add_css_class("title")
        title.set_xalign(0.0)
        self.append(title)

        new_btn = Gtk.Button(label="چت جدید")
        new_btn.add_css_class("sidebar-btn")
        new_btn.connect("clicked", lambda *_: self.new_chat())
        self.append(new_btn)

        rename_btn = Gtk.Button(label="تغییر نام")
        rename_btn.add_css_class("sidebar-btn")
        rename_btn.connect("clicked", lambda *_: self.rename_current())
        self.append(rename_btn)

        self.chat_list = Gtk.ListBox()
        self.chat_list.set_selection_mode(Gtk.SelectionMode.SINGLE)
        self.chat_list.connect("row-activated", self.on_chat_selected)
        scroll = Gtk.ScrolledWindow()
        scroll.set_vexpand(True)
        scroll.set_child(self.chat_list)
        self.append(scroll)

        del_btn = Gtk.Button(label="حذف")
        del_btn.add_css_class("sidebar-btn")
        del_btn.connect("clicked", lambda *_: self.delete_current())
        self.append(del_btn)

        self.refresh()

    def refresh(self):
        owner = self.owner
        child = self.chat_list.get_first_child()
        while child is not None:
            nxt = child.get_next_sibling()
            self.chat_list.remove(child)
            child = nxt
        for chat in owner.store.list_chats():
            row = Gtk.ListBoxRow()
            lbl = Gtk.Label(label=chat["title"])
            lbl.set_xalign(0.0)
            if chat["id"] == owner.store.main_id:
                lbl.set_markup("<b>Main</b>")
            row.set_child(lbl)
            row.chat_id = chat["id"]
            self.chat_list.append(row)
        if owner.current_chat_id:
            row = self.chat_list.get_first_child()
            while row is not None:
                if getattr(row, "chat_id", None) == owner.current_chat_id:
                    self.chat_list.select_row(row)
                    break
                row = row.get_next_sibling()

    def on_chat_selected(self, _listbox, row):
        if row is not None and getattr(row, "chat_id", None):
            self.owner._switch_chat(row.chat_id)

    def new_chat(self):
        chat = self.owner.store.create_chat("New chat")
        self.owner._switch_chat(chat["id"])

    def delete_current(self):
        owner = self.owner
        if owner.current_chat_id == owner.store.main_id:
            toast = Adw.Toast.new("Cannot delete main chat")
            toast.set_timeout(2)
            owner.toasts.add_toast(toast)
            return
        owner.store.delete_chat(owner.current_chat_id)
        owner._switch_chat(owner.store.main_id)

    def rename_current(self):
        owner = self.owner
        chat = owner.store.get(owner.current_chat_id)
        if not chat:
            return
        dialog = Adw.MessageDialog.new(owner, "تغییر نام چت", None)
        entry = Gtk.Entry()
        entry.set_text(chat["title"])
        dialog.set_extra_child(entry)
        dialog.add_response("cancel", "لغو")
        dialog.add_response("rename", "ذخیره")
        dialog.set_response_appearance("rename", Adw.ResponseAppearance.SUGGESTED)

        def done(_dialog, response):
            if response == "rename":
                title = entry.get_text().strip()
                if title:
                    owner.store.rename_chat(chat["id"], title)
                    self.refresh()

        dialog.connect("response", done)
        dialog.present()

    def toggle(self):
        self.set_visible(not self.get_visible())
