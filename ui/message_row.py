"""One chat message row with bubble, hover actions and context menu."""

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Gtk, Pango

from ui.widgets import Orb
from ui.text import is_rtl


class MessageRow(Gtk.Box):
    """A single user or assistant message with actions and selection."""

    def __init__(self, chat_view, role, text, timestamp=None, index=0,
                 streaming=False, provider=None, model=None):
        super().__init__(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.chat_view = chat_view
        self.owner = chat_view.owner
        self.role = role
        self.text = text
        self.timestamp = timestamp
        self.index = index
        self.streaming = streaming
        self.provider = provider
        self.model = model
        self._updating_check = False
        self._popover = None

        self.add_css_class("message-row")
        self.add_css_class(role)
        if role == "user":
            self.set_halign(Gtk.Align.END)
        else:
            self.set_halign(Gtk.Align.START)

        self.check = Gtk.CheckButton()
        self.check.add_css_class("select-check")
        self.check.set_valign(Gtk.Align.CENTER)
        self.check.set_visible(False)
        self.check.set_can_focus(False)
        self.check.connect("toggled", self._on_check_toggled)
        self.append(self.check)

        if role == "assistant":
            self.append(Orb(30))

        self.col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        self.col.set_halign(Gtk.Align.END if role == "user" else Gtk.Align.START)
        self.col.set_hexpand(False)

        self.bubble = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
        self.bubble.add_css_class("bubble")
        self.bubble.add_css_class(role)
        self.bubble.set_halign(Gtk.Align.END if role == "user" else Gtk.Align.START)
        self.col.append(self.bubble)

        self.label = Gtk.Label(label=text)
        self.label.add_css_class("message-text")
        self.label.set_wrap(True)
        self.label.set_wrap_mode(Pango.WrapMode.WORD_CHAR)
        self.label.set_xalign(0.0)
        self.label.set_hexpand(False)
        max_chars = 40 if role == "assistant" else 28
        self.label.set_max_width_chars(max_chars)
        self.label.set_selectable(True)
        self.label.set_direction(
            Gtk.TextDirection.RTL if is_rtl(text) else Gtk.TextDirection.LTR
        )
        self.bubble.append(self.label)

        self.meta = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        self.meta.add_css_class("message-meta")
        self.meta.set_halign(Gtk.Align.END if role == "user" else Gtk.Align.START)
        if timestamp:
            ts = Gtk.Label(label=timestamp)
            ts.add_css_class("timestamp")
            self.meta.append(ts)
        info_parts = []
        if self.role == "assistant":
            if self.provider:
                info_parts.append(str(self.provider))
            if self.model:
                info_parts.append(str(self.model))
        if info_parts:
            info = Gtk.Label(label=" · ".join(info_parts))
            info.add_css_class("message-info")
            self.meta.append(info)
        self.bubble.append(self.meta)

        self.actions = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=2)
        self.actions.add_css_class("message-actions")
        self.actions.set_halign(Gtk.Align.END if role == "user" else Gtk.Align.START)
        self.col.append(self.actions)

        self.copy_btn = self._make_action("edit-copy-symbolic", "کپی متن")
        self.copy_btn.connect("clicked", lambda *_: self._copy())
        self.actions.append(self.copy_btn)

        self.regenerate_btn = None
        if role == "assistant":
            self.regenerate_btn = self._make_action(
                "view-refresh-symbolic", "تولید مجدد پاسخ"
            )
            self.regenerate_btn.connect("clicked", lambda *_: self._regenerate())
            self.actions.append(self.regenerate_btn)

        self.more_btn = self._make_more_button()
        self.actions.append(self.more_btn)

        if streaming:
            self.actions.set_visible(False)
            self.meta.set_visible(False)

        self.append(self.col)

        right_click = Gtk.GestureClick()
        right_click.set_button(3)
        right_click.connect("pressed", self._on_right_click)
        self.bubble.add_controller(right_click)

        left_click = Gtk.GestureClick()
        left_click.set_button(1)
        left_click.connect("pressed", self._on_bubble_pressed)
        self.bubble.add_controller(left_click)

    # ------------------------------------------------------------------
    # Widget helpers
    # ------------------------------------------------------------------
    def _make_action(self, icon_name, tooltip):
        button = Gtk.Button()
        button.add_css_class("icon-btn")
        button.add_css_class("message-action")
        button.set_child(Gtk.Image.new_from_icon_name(icon_name))
        button.set_tooltip_text(tooltip)
        return button

    def _make_more_button(self):
        popover = Gtk.Popover()
        popover.add_css_class("message-menu")
        popover.set_has_arrow(False)

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        box.add_css_class("menu-box")
        popover.set_child(box)

        self._menu_copy = self._menu_item(
            "کپی متن", "edit-copy-symbolic", self._copy
        )
        box.append(self._menu_copy)

        self._menu_regenerate = self._menu_item(
            "تولید مجدد پاسخ", "view-refresh-symbolic", self._regenerate
        )
        box.append(self._menu_regenerate)

        self._menu_select = self._menu_item(
            "انتخاب پیام", "object-select-symbolic", self._select
        )
        box.append(self._menu_select)

        self._menu_copy_all = self._menu_item(
            "کپی کل گفتگو", "edit-copy-symbolic", self._copy_all
        )
        box.append(self._menu_copy_all)

        separator = Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL)
        separator.add_css_class("menu-separator")
        box.append(separator)

        self._menu_delete = self._menu_item(
            "حذف پیام", "user-trash-symbolic", self._delete, destructive=True
        )
        box.append(self._menu_delete)

        self._popover = popover

        button = Gtk.MenuButton()
        button.add_css_class("icon-btn")
        button.add_css_class("message-action")
        button.set_has_frame(False)
        button.set_icon_name("view-more-symbolic")
        button.set_tooltip_text("گزینه‌ها")
        button.set_popover(popover)
        return button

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
        button.connect("clicked", lambda *_: self._run_menu(callback))
        return button

    def _run_menu(self, callback):
        if self._popover is not None:
            self._popover.popdown()
        callback()

    # ------------------------------------------------------------------
    # State updates
    # ------------------------------------------------------------------
    def update_actions(self, can_regenerate, editable):
        if self.streaming:
            return
        show_regen = self.role == "assistant" and can_regenerate
        if self.regenerate_btn is not None:
            self.regenerate_btn.set_visible(show_regen)
            self.regenerate_btn.set_sensitive(editable)
        self._menu_regenerate.set_visible(show_regen)
        self._menu_regenerate.set_sensitive(editable)
        self._menu_delete.set_sensitive(editable)
        self._menu_select.set_sensitive(editable)
        self.copy_btn.set_sensitive(True)
        self._menu_copy.set_sensitive(True)
        self._menu_copy_all.set_sensitive(True)

    def set_selection_mode(self, active):
        self.check.set_visible(active)
        if self.streaming:
            return
        self.actions.set_visible(not active)
        self.label.set_selectable(not active)
        if not active:
            self.set_selected(False)

    def set_selected(self, selected):
        self._updating_check = True
        self.check.set_active(selected)
        self._updating_check = False

    def close_menu(self):
        if self._popover is not None:
            self._popover.popdown()

    def set_text(self, text):
        self.text = text
        self.label.set_label(text)
        self.label.set_direction(
            Gtk.TextDirection.RTL if is_rtl(text) else Gtk.TextDirection.LTR
        )

    # ------------------------------------------------------------------
    # Events
    # ------------------------------------------------------------------
    def _on_check_toggled(self, _button):
        if self._updating_check:
            return
        self.chat_view.on_row_checked(self, self.check.get_active())

    def _on_right_click(self, _gesture, _n_press, _x, _y):
        if self.chat_view.selection_mode or self.streaming:
            return
        self.more_btn.popup()

    def _on_bubble_pressed(self, _gesture, _n_press, _x, _y):
        if self.chat_view.selection_mode and not self.streaming:
            self.check.set_active(not self.check.get_active())

    # ------------------------------------------------------------------
    # Actions
    # ------------------------------------------------------------------
    def _copy(self):
        self.owner._copy_text(self.text)

    def _regenerate(self):
        self.owner._regenerate_last()

    def _select(self):
        self.chat_view.enter_selection_mode(self)

    def _copy_all(self):
        self.owner._copy_all()

    def _delete(self):
        self.owner._delete_messages([self.index])
