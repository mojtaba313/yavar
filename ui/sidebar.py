"""Sidebar drawer with the conversation list and chat actions."""

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Gtk, Gdk, Adw, Pango


class Sidebar(Gtk.Box):
    def __init__(self, owner):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.owner = owner
        self.add_css_class("sidebar")
        self.set_size_request(310, -1)
        self.set_hexpand(False)

        top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        title = Gtk.Label(label="گفتگوها")
        title.add_css_class("sidebar-title")
        title.set_xalign(0.0)
        title.set_hexpand(True)
        top.append(title)

        close_btn = Gtk.Button()
        close_btn.add_css_class("icon-btn")
        close_btn.set_tooltip_text("بستن نوار")
        close_btn.set_child(Gtk.Image.new_from_icon_name("window-close-symbolic"))
        close_btn.connect("clicked", lambda *_: owner._close_sidebar())
        top.append(close_btn)
        self.append(top)

        new_btn = Gtk.Button(label="گفتگوی جدید")
        new_btn.add_css_class("sidebar-primary")
        new_btn.set_child(self._button_content("list-add-symbolic", "گفتگوی جدید"))
        new_btn.connect("clicked", lambda *_: self.new_chat())
        self.append(new_btn)

        self.chat_list = Gtk.ListBox()
        self.chat_list.add_css_class("chat-list")
        self.chat_list.set_selection_mode(Gtk.SelectionMode.SINGLE)
        self.chat_list.connect("row-activated", self.on_chat_selected)
        scroll = Gtk.ScrolledWindow()
        scroll.set_vexpand(True)
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroll.set_child(self.chat_list)
        self.append(scroll)

        self.refresh()

    def _button_content(self, icon_name, label):
        box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        box.set_halign(Gtk.Align.CENTER)
        icon = Gtk.Image.new_from_icon_name(icon_name)
        text = Gtk.Label(label=label)
        box.append(icon)
        box.append(text)
        return box

    def refresh(self):
        owner = self.owner
        child = self.chat_list.get_first_child()
        while child is not None:
            nxt = child.get_next_sibling()
            self.chat_list.remove(child)
            child = nxt
        for chat in owner.store.list_chats():
            row = Gtk.ListBoxRow()
            row.add_css_class("chat-row")
            content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
            content.add_css_class("chat-row-box")
            is_main = chat["id"] == owner.store.main_id
            title = chat["title"]
            if is_main and title == "Main":
                title = "گفتگوی اصلی"
            lbl = Gtk.Label(label=title)
            lbl.set_xalign(0.0)
            lbl.set_hexpand(True)
            lbl.set_ellipsize(Pango.EllipsizeMode.END)
            lbl.set_tooltip_text(title)
            lbl.set_direction(Gtk.TextDirection.RTL)
            if is_main:
                lbl.add_css_class("main-chat")
            content.append(lbl)
            row.set_child(content)
            row.chat_id = chat["id"]
            row.menu = self._build_row_menu(chat, row)
            right_click = Gtk.GestureClick()
            right_click.set_button(3)
            right_click.connect("pressed", self._on_row_right_click, row)
            row.add_controller(right_click)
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
            self.owner._close_sidebar()

    def new_chat(self):
        chat = self.owner.store.create_chat("گفتگوی جدید")
        self.owner._switch_chat(chat["id"])
        self.owner._close_sidebar()

    def _build_row_menu(self, chat, row):
        popover = Gtk.Popover()
        popover.add_css_class("message-menu")
        popover.set_has_arrow(False)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        box.add_css_class("menu-box")
        popover.set_child(box)

        box.append(self._menu_item(
            "تغییر نام", "document-edit-symbolic",
            lambda: self.rename_chat(chat["id"], popover),
        ))
        box.append(self._menu_item(
            "کپی گفتگو", "edit-copy-symbolic",
            lambda: self.copy_chat(chat["id"], popover),
        ))
        box.append(self._menu_item(
            "پاک کردن گفتگو", "edit-clear-all-symbolic",
            lambda: self.clear_chat(chat["id"], popover),
        ))
        separator = Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL)
        separator.add_css_class("menu-separator")
        box.append(separator)
        is_main = chat["id"] == self.owner.store.main_id
        delete_item = self._menu_item(
            "حذف گفتگو", "user-trash-symbolic",
            lambda: self.delete_chat(chat["id"], popover),
            destructive=True,
        )
        delete_item.set_sensitive(not is_main)
        delete_item.set_tooltip_text("گفتگوی اصلی را نمی‌توان حذف کرد" if is_main else None)
        box.append(delete_item)
        popover.connect("closed", self._on_menu_closed, row)
        return popover

    def _menu_item(self, label, icon_name, callback, destructive=False):
        button = Gtk.Button()
        button.add_css_class("menu-item")
        if destructive:
            button.add_css_class("destructive")
        content = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        content.set_direction(Gtk.TextDirection.RTL)
        icon = Gtk.Image.new_from_icon_name(icon_name)
        icon.add_css_class("menu-icon")
        text = Gtk.Label(label=label)
        text.set_xalign(1.0)
        text.set_hexpand(True)
        content.append(icon)
        content.append(text)
        button.set_child(content)
        button.connect("clicked", lambda *_: callback())
        return button

    def _on_row_right_click(self, _gesture, _n_press, x, y, row):
        popover = row.menu
        if popover.get_parent() is not None:
            return
        popover.set_parent(row)
        popover.set_pointing_to(Gdk.Rectangle(x=x, y=y, width=1, height=1))
        popover.popup()

    def _on_menu_closed(self, popover, _row):
        popover.unparent()

    def copy_chat(self, chat_id, popover=None):
        if popover is not None:
            popover.popdown()
        owner = self.owner
        messages = owner.store.load_messages(chat_id)
        if not messages:
            owner._toast("پیامی برای کپی وجود ندارد")
            return
        parts = []
        for item in messages:
            who = "کاربر" if item.get("role") == "user" else "یاور"
            when = item.get("time")
            head = f"{who} ({when}):" if when else f"{who}:"
            parts.append(f"{head}\n{item.get('text', '')}")
        owner._copy_text("\n\n".join(parts), toast_text="گفتگو کپی شد")

    def clear_chat(self, chat_id=None, popover=None):
        if popover is not None:
            popover.popdown()
        owner = self.owner
        if chat_id is None:
            chat_id = owner.current_chat_id
        chat = owner.store.get(chat_id)
        if not chat:
            return
        if chat_id == owner.current_chat_id and owner._busy:
            owner._toast("تا پایان پاسخ صبر کنید")
            return
        owner.store.save_messages(chat_id, [])
        responder = owner.responders.get(chat_id)
        if responder is not None:
            responder.clear()
        if chat_id == owner.current_chat_id:
            owner._on_clear()
            self.refresh()
            return
        self.refresh()
        owner._toast("گفتگو پاک شد")

    def delete_chat(self, chat_id=None, popover=None):
        if popover is not None:
            popover.popdown()
        owner = self.owner
        if chat_id is None:
            chat_id = owner.current_chat_id
        if chat_id == owner.store.main_id:
            owner._toast("گفتگوی اصلی را نمی‌توان حذف کرد")
            return
        if chat_id == owner.current_chat_id and owner._busy:
            owner._toast("تا پایان پاسخ صبر کنید")
            return
        chat = owner.store.get(chat_id)
        if not chat:
            return
        dialog = Adw.MessageDialog.new(
            owner,
            "حذف گفتگو",
            f"گفتگوی «{chat['title']}» حذف شود؟",
        )
        dialog.add_response("cancel", "لغو")
        dialog.add_response("delete", "حذف")
        dialog.set_response_appearance("delete", Adw.ResponseAppearance.DESTRUCTIVE)
        dialog.set_default_response("cancel")
        dialog.set_close_response("cancel")

        def done(_dialog, response):
            if response != "delete":
                return
            was_current = chat_id == owner.current_chat_id
            owner.store.delete_chat(chat_id)
            owner.responders.pop(chat_id, None)
            if was_current:
                owner._switch_chat(owner.store.main_id)
            self.refresh()
            owner._toast("گفتگو حذف شد")

        dialog.connect("response", done)
        dialog.present()

    def delete_current(self):
        self.delete_chat()

    def rename_chat(self, chat_id=None, popover=None):
        if popover is not None:
            popover.popdown()
        owner = self.owner
        if chat_id is None:
            chat_id = owner.current_chat_id
        chat = owner.store.get(chat_id)
        if not chat:
            return
        dialog = Adw.MessageDialog.new(owner, "تغییر نام چت", None)
        entry = Gtk.Entry()
        entry.set_text(chat["title"])
        entry.set_placeholder_text("نام گفتگو")
        entry.set_direction(Gtk.TextDirection.RTL)
        dialog.set_extra_child(entry)
        dialog.add_response("cancel", "لغو")
        dialog.add_response("rename", "ذخیره")
        dialog.set_response_appearance("rename", Adw.ResponseAppearance.SUGGESTED)
        dialog.set_default_response("rename")
        dialog.set_close_response("cancel")

        def done(_dialog, response):
            if response == "rename":
                title = entry.get_text().strip()
                if title:
                    owner.store.rename_chat(chat_id, title)
                    self.refresh()

        dialog.connect("response", done)
        dialog.present()

    def rename_current(self):
        self.rename_chat()

    def toggle(self):
        self.owner._toggle_sidebar()
