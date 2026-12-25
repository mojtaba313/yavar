"""Persistent storage for the chat history.

This module is the single place that reads and writes chat messages to
disk. The UI calls it; it does not know about GTK. To change where or
how data is stored, change only this file.
"""

import json
import os

DEFAULT_PATH = os.path.expanduser("~/.local/share/yavar/messages.json")


class ChatStorage:
    """Load and save the chat history as a JSON list of messages."""

    def __init__(self, path=DEFAULT_PATH):
        self.path = path

    def load(self):
        """Return the saved messages as a list of dicts.

        Each dict has keys: role, text, time. Returns [] on any error.
        """
        try:
            with open(self.path, encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, list):
                return data
        except (OSError, ValueError, TypeError):
            pass
        return []

    def save(self, messages):
        """Write the given list of message dicts to disk."""
        try:
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            with open(self.path, "w", encoding="utf-8") as f:
                json.dump(messages, f, ensure_ascii=False, indent=2)
        except OSError:
            pass

    def clear(self):
        """Delete the saved history file."""
        try:
            os.remove(self.path)
        except OSError:
            pass