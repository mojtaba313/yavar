"""Model providers.

Each provider turns a user prompt into a reply string. The Responder
picks one based on the Config. Add a new provider by subclassing
Provider and implementing complete().
"""

import json
import urllib.error
import urllib.request


class Provider:
    def complete(self, prompt: str) -> str:
        raise NotImplementedError


class OllamaProvider(Provider):
    def __init__(self, base_url="http://localhost:11434", model="qwen2.5:3b"):
        self.base_url = base_url.rstrip("/")
        self.model = model

    def complete(self, prompt):
        url = self.base_url + "/api/chat"
        body = {
            "model": self.model,
            "messages": [{"role": "user", "content": prompt}],
            "stream": False,
        }
        req = urllib.request.Request(
            url,
            data=json.dumps(body).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=120) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            return data.get("message", {}).get("content", "").strip() or "(empty reply)"
        except urllib.error.URLError as e:
            return f"Could not reach Ollama: {e.reason}. Is it running?"
        except Exception as e:  # noqa: BLE001 - show friendly errors in UI
            return f"Ollama error: {e}"


class OpenAICompatibleProvider(Provider):
    def __init__(self, base_url, model, api_key=""):
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.api_key = api_key

    def complete(self, prompt):
        if not self.model:
            return "No model set. Open settings and choose a model."
        if not self.api_key:
            return "No API key set. Open settings and add your key."
        url = self.base_url + "/chat/completions"
        body = {
            "model": self.model,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0.7,
        }
        headers = {
            "Content-Type": "application/json",
            "Authorization": "Bearer " + self.api_key,
        }
        req = urllib.request.Request(
            url,
            data=json.dumps(body).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=120) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            choices = data.get("choices") or []
            if not choices:
                return "(empty reply)"
            return choices[0].get("message", {}).get("content", "").strip() or "(empty reply)"
        except urllib.error.HTTPError as e:
            try:
                detail = e.read().decode("utf-8")
            except Exception:  # noqa: BLE001
                detail = str(e)
            return f"API error {e.code}: {detail}"
        except urllib.error.URLError as e:
            return f"Could not reach API: {e.reason}"
        except Exception as e:  # noqa: BLE001
            return f"API error: {e}"