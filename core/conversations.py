"""Persistent storage for multiple conversations.

Each conversation has its own message list. One conversation is marked as
the main chat and cannot be deleted.
"""

import json
import os
import uuid
from pathlib import Path

BASE_DIR = Path(os.path.expanduser("~/.local/share/yavar"))
INDEX_PATH = BASE_DIR / "index.json"
CHATS_DIR = BASE_DIR / "chats"
OLD_MESSAGES = BASE_DIR / "messages.json"


class ConversationStore:
    def __init__(self, base_dir=BASE_DIR):
        self.base_dir = Path(base_dir)
        self.index_path = self.base_dir / "index.json"
        self.chats_dir = self.base_dir / "chats"
        self.chats_dir.mkdir(parents=True, exist_ok=True)
        self.chats = []  # list of {id, title, created}
        self.main_id = None
        self._load()

    def _load(self):
        try:
            with open(self.index_path, encoding="utf-8") as f:
                data = json.load(f)
            self.chats = data.get("chats", [])
            self.main_id = data.get("main_id")
        except (OSError, ValueError, TypeError):
            self.chats = []
            self.main_id = None

        if not self.chats:
            self._migrate_old_messages()
            if not self.chats:
                self.create_chat("Main", main=True)
        if not self.main_id or not self.get(self.main_id):
            self.main_id = self.chats[0]["id"]
            self._save_index()

    def _migrate_old_messages(self):
        if not OLD_MESSAGES.exists():
            return
        try:
            with open(OLD_MESSAGES, encoding="utf-8") as f:
                msgs = json.load(f)
        except (OSError, ValueError, TypeError):
            msgs = []
        chat = self.create_chat("Main", main=True)
        if msgs:
            self.save_messages(chat["id"], msgs)

    def _save_index(self):
        try:
            self.base_dir.mkdir(parents=True, exist_ok=True)
            with open(self.index_path, "w", encoding="utf-8") as f:
                json.dump(
                    {"chats": self.chats, "main_id": self.main_id},
                    f,
                    ensure_ascii=False,
                    indent=2,
                )
        except OSError:
            pass

    def list_chats(self):
        return list(self.chats)

    def get(self, chat_id):
        for c in self.chats:
            if c["id"] == chat_id:
                return c
        return None

    def create_chat(self, title="New chat", main=False):
        chat = {
            "id": uuid.uuid4().hex,
            "title": title or "New chat",
            "created": __import__("datetime").datetime.now().isoformat(),
        }
        self.chats.append(chat)
        if main or self.main_id is None:
            self.main_id = chat["id"]
        self._save_index()
        self.save_messages(chat["id"], [])
        return chat

    def delete_chat(self, chat_id):
        if chat_id == self.main_id:
            return False
        self.chats = [c for c in self.chats if c["id"] != chat_id]
        path = self.chats_dir / (chat_id + ".json")
        try:
            path.unlink()
        except OSError:
            pass
        self._save_index()
        return True

    def rename_chat(self, chat_id, title):
        chat = self.get(chat_id)
        if not chat:
            return False
        chat["title"] = title or chat["title"]
        self._save_index()
        return True

    def chat_path(self, chat_id):
        return self.chats_dir / (chat_id + ".json")

    def load_messages(self, chat_id):
        try:
            with open(self.chat_path(chat_id), encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, list):
                return data
        except (OSError, ValueError, TypeError):
            pass
        return []

    def save_messages(self, chat_id, messages):
        try:
            self.chats_dir.mkdir(parents=True, exist_ok=True)
            with open(self.chat_path(chat_id), "w", encoding="utf-8") as f:
                json.dump(messages, f, ensure_ascii=False, indent=2)
        except OSError:
            pass

    @property
    def main_chat(self):
        return self.get(self.main_id)
