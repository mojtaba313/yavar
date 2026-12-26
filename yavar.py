#!/usr/bin/env python3
"""Entry point for Yavar.

Starts the GTK4 application with app-id "yavar" so niri can match it.

A second invocation toggles the running window instead of starting a
second instance: this makes Yavar behave like the niri/DMS notepad
(Super+N style toggle).
"""

import os
import signal
import sys

# Make sure the project root is on the path when run directly.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

CACHE_DIR = os.path.expanduser("~/.cache/yavar")
PID_FILE = os.path.join(CACHE_DIR, "yavar.pid")


def _read_pid():
    try:
        with open(PID_FILE) as f:
            return int(f.read().strip())
    except (OSError, ValueError):
        return None


def _process_alive(pid):
    try:
        os.kill(pid, 0)
        return True
    except (OSError, ValueError):
        return False


# If an instance is already running, toggle it and exit.
existing = _read_pid()
if existing is not None and _process_alive(existing) and existing != os.getpid():
    try:
        os.kill(existing, signal.SIGUSR1)
        sys.exit(0)
    except OSError:
        pass

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")

from gi.repository import Gtk, GLib, Adw
try:
    from gi.repository import GLibUnix
except ImportError:  # older PyGObject
    GLibUnix = GLib

GLib.set_prgname("yavar")

from core.config import Config
from core.responder import Responder
from core.storage import ChatStorage
from ui.window import ChatWindow


class YavarApplication(Adw.Application):
    def __init__(self):
        super().__init__(application_id="yavar")
        self.window = None
        GLibUnix.signal_add(GLib.PRIORITY_DEFAULT, signal.SIGUSR1, self._on_toggle)

    def do_startup(self):
        Adw.Application.do_startup(self)
        # Use a dark UI regardless of the system theme.
        Adw.StyleManager.get_default().set_color_scheme(Adw.ColorScheme.FORCE_DARK)

    def do_activate(self):
        if self.window is None:
            config = Config()
            responder = Responder(config)
            storage = ChatStorage()
            self.window = ChatWindow(self, responder, storage, config)
            os.makedirs(CACHE_DIR, exist_ok=True)
            with open(PID_FILE, "w") as f:
                f.write(str(os.getpid()))
        self.window.present()

    def _on_toggle(self):
        if self.window is None:
            self.activate()
            return True
        if self.window.get_visible():
            self.window.set_visible(False)
        else:
            self.window.present()
        return True

    def do_shutdown(self):
        try:
            if os.path.exists(PID_FILE):
                os.remove(PID_FILE)
        except OSError:
            pass
        Gtk.Application.do_shutdown(self)


def main():
    app = YavarApplication()
    return app.run(sys.argv)


if __name__ == "__main__":
    sys.exit(main())
