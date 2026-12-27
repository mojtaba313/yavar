"""Main-chat control commands (/new, /switch, /send, ...)."""

import datetime


class CommandHandler:
    def __init__(self, window):
        self.window = window

    def _store(self):
        return self.window.store

    def find_chat(self, title):
        title = (title or "").strip().lower()
        for chat in self._store().list_chats():
            if chat["title"].lower() == title:
                return chat
        for chat in self._store().list_chats():
            if title in chat["title"].lower():
                return chat
        return None

    def execute(self, message):
        w = self.window
        parts = message.strip().split()
        cmd = parts[0].lower() if parts else ""

        if cmd == "/help":
            return ("Commands: /new [title], /list, /switch <title>, "
                    "/delete <title>, /rename <old> <new>, /send <title> <msg>")
        if cmd == "/list":
            return "\n".join(
                ("* " if c["id"] == w.store.main_id else "  ") + c["title"]
                for c in w.store.list_chats()
            )
        if cmd == "/new":
            title = " ".join(parts[1:]) or "New chat"
            chat = w.store.create_chat(title)
            w._switch_chat(chat["id"])
            return f"Created chat: {chat['title']}"
        if cmd == "/switch":
            title = " ".join(parts[1:])
            chat = self.find_chat(title)
            if not chat:
                return f"Chat not found: {title}"
            w._switch_chat(chat["id"])
            return f"Switched to: {chat['title']}"
        if cmd == "/delete":
            title = " ".join(parts[1:])
            chat = self.find_chat(title)
            if not chat:
                return f"Chat not found: {title}"
            if chat["id"] == w.store.main_id:
                return "Cannot delete main chat."
            w.store.delete_chat(chat["id"])
            if w.current_chat_id == chat["id"]:
                w._switch_chat(w.store.main_id)
            else:
                w._refresh_sidebar()
            return f"Deleted chat: {chat['title']}"
        if cmd == "/rename":
            if len(parts) < 3:
                return "Usage: /rename <old> <new>"
            old = parts[1]
            new = " ".join(parts[2:])
            chat = self.find_chat(old)
            if not chat:
                return f"Chat not found: {old}"
            w.store.rename_chat(chat["id"], new)
            w._refresh_sidebar()
            return f"Renamed to: {new}"
        if cmd == "/send":
            if len(parts) < 3:
                return "Usage: /send <title> <message>"
            title = parts[1]
            msg = " ".join(parts[2:])
            chat = self.find_chat(title)
            if not chat:
                return f"Chat not found: {title}"
            responder = w._get_responder(chat["id"])
            reply = responder.get_response(msg)
            now = datetime.datetime.now().strftime("%H:%M")
            provider = w.config.provider
            try:
                model = w.config.section(provider).get("model", "")
            except Exception:
                model = ""
            target_msgs = w.store.load_messages(chat["id"])
            target_msgs.append({"role": "user", "text": msg, "time": now,
                               "provider": provider, "model": model})
            target_msgs.append({"role": "assistant", "text": reply, "time": now,
                               "provider": provider, "model": model})
            w.store.save_messages(chat["id"], target_msgs)
            return f"[{chat['title']}] {reply}"
        return "Unknown command. Type /help."
