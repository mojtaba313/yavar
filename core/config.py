"""Application configuration (provider, base URL, model, API key).

Stored at ~/.config/yavar/config.json. The UI edits it; the Responder
reads it. Keeping this in core/ means the UI and the responder agree on
one source of truth.
"""

import json
import os

CONFIG_PATH = os.path.expanduser("~/.config/yavar/config.json")

_DEFAULT = {
    "provider": "ollama",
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

    def section(self, name):
        return self.data.setdefault(name, dict(_DEFAULT.get(name, {})))