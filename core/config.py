"""Application configuration (provider, base URL, model, API key, prompts).

Stored at ~/.config/yavar/config.json. The UI edits it; the Responder
reads it. Keeping this in core/ means the UI and the responder agree on
one source of truth.
"""

import json
import os

CONFIG_PATH = os.path.expanduser("~/.config/yavar/config.json")

DEFAULT_SYSTEM_PROMPT = """You are Yavar, a helpful assistant. Recognize the language of the user's latest message yourself and reply in that same language, regardless of the language of any memory or context.

Return ONLY valid JSON, no markdown, with this exact shape:
{"reply": "...", "summary": ["..."], "pinned_facts": ["..."]}

Rules for "summary":
- Keep: names, preferences, decisions, task state, important facts.
- Drop: greetings, repetition, small talk, irrelevant details.
- Each item is one short line.
- Keep at most 12 lines and 600 characters total.
- If a limit is reached, drop the oldest line.

Rules for "pinned_facts":
- Only facts that must never be forgotten (name, constraints).
- Do not include the user's language.
- Do not duplicate existing pinned facts.

If you cannot follow JSON, reply with plain text only."""

DEFAULT_FALLBACK_PROMPT = (
    "You are a helpful assistant. Recognize the language of the user's "
    "latest message yourself and reply in that same language, regardless "
    "of the language of any memory or context."
)

_DEFAULT = {
    "provider": "ollama",
    "system_prompt": DEFAULT_SYSTEM_PROMPT,
    "fallback_prompt": DEFAULT_FALLBACK_PROMPT,
    "ollama": {
        "base_url": "http://localhost:11434",
        "model": "qwen2.5:3b",
    },
    "openai": {
        "base_url": "https://openrouter.ai/api/v1",
        "model": "",
        "api_key": "",
    },
}


class Config:
    def __init__(self, path=CONFIG_PATH):
        self.path = path
        self.data = dict(_DEFAULT)
        self._load()

    def _load(self):
        try:
            with open(self.path, encoding="utf-8") as f:
                saved = json.load(f)
            if isinstance(saved, dict):
                for key in _DEFAULT:
                    if key in saved:
                        if isinstance(_DEFAULT[key], dict) and isinstance(saved[key], dict):
                            merged = dict(_DEFAULT[key])
                            merged.update(saved[key])
                            self.data[key] = merged
                        else:
                            self.data[key] = saved[key]
        except (OSError, ValueError, TypeError):
            pass

    def save(self):
        try:
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            with open(self.path, "w", encoding="utf-8") as f:
                json.dump(self.data, f, ensure_ascii=False, indent=2)
        except OSError:
            pass

    @property
    def provider(self):
        return self.data.get("provider", "ollama")

    @provider.setter
    def provider(self, value):
        self.data["provider"] = value

    @property
    def system_prompt(self):
        value = self.data.get("system_prompt", "")
        if not isinstance(value, str) or not value.strip():
            return DEFAULT_SYSTEM_PROMPT
        return value

    @system_prompt.setter
    def system_prompt(self, value):
        self.data["system_prompt"] = value if value else DEFAULT_SYSTEM_PROMPT

    @property
    def fallback_prompt(self):
        value = self.data.get("fallback_prompt", "")
        if not isinstance(value, str) or not value.strip():
            return DEFAULT_FALLBACK_PROMPT
        return value

    @fallback_prompt.setter
    def fallback_prompt(self, value):
        self.data["fallback_prompt"] = value if value else DEFAULT_FALLBACK_PROMPT

    def section(self, name):
        return self.data.setdefault(name, dict(_DEFAULT.get(name, {})))
