"""Responder: the single place that turns a user message into a reply.

Phase 2: delegates to a configured provider (local Ollama or an
OpenAI-compatible API). The UI only calls get_response(), so the
provider can change without touching the UI.
"""

from core.config import Config
from core.providers import OllamaProvider, OpenAICompatibleProvider


class Responder:
    def __init__(self, config=None):
        self.config = config if config is not None else Config()
        self.provider = self._build_provider()

    def _build_provider(self):
        if self.config.provider == "ollama":
            s = self.config.section("ollama")
            return OllamaProvider(s.get("base_url", ""), s.get("model", ""))
        s = self.config.section("openai")
        return OpenAICompatibleProvider(
            s.get("base_url", ""), s.get("model", ""), s.get("api_key", "")
        )

    def reload(self):
        """Rebuild the provider after settings change."""
        self.provider = self._build_provider()

    def get_response(self, user_message: str) -> str:
        try:
            return self.provider.complete(user_message)
        except Exception as e:  # noqa: BLE001 - never crash the UI
            return f"Error: {e}"