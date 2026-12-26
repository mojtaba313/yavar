"""Model providers.

Each provider turns a user prompt into a reply string. The Responder
picks one based on the Config. Add a new provider by subclassing
Provider and implementing complete().
"""

import json
import urllib.error
import urllib.request


class Provider:
    def complete(self, messages, json_mode=False) -> str:
        """Send a list of {role, content} messages and return raw text.

        When json_mode is True, ask the provider to return JSON only.
        """
        raise NotImplementedError

    def stream(self, messages, json_mode=False):
        """Yield raw text chunks as they arrive."""
        raise NotImplementedError


class OllamaProvider(Provider):
    def __init__(self, base_url="http://localhost:11434", model="qwen2.5:3b"):
        self.base_url = base_url.rstrip("/")
        self.model = model

    def complete(self, messages, json_mode=False):
        url = self.base_url + "/api/chat"
        body = {
            "model": self.model,
            "messages": messages,
            "stream": False,
            "options": {"temperature": 0.3},
        }
        if json_mode:
            body["format"] = "json"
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

    def stream(self, messages, json_mode=False):
        url = self.base_url + "/api/chat"
        body = {
            "model": self.model,
            "messages": messages,
            "stream": True,
            "options": {"temperature": 0.3},
        }
        if json_mode:
            body["format"] = "json"
        req = urllib.request.Request(
            url,
            data=json.dumps(body).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=120) as resp:
                for raw in resp:
                    line = raw.decode("utf-8", errors="replace").strip()
                    if not line:
                        continue
                    try:
                        data = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    content = data.get("message", {}).get("content", "")
                    if content:
                        yield content
                    if data.get("done"):
                        break
        except urllib.error.URLError as e:
            yield f"Could not reach Ollama: {e.reason}. Is it running?"
        except Exception as e:  # noqa: BLE001
            yield f"Ollama error: {e}"


class OpenAICompatibleProvider(Provider):
    def __init__(self, base_url, model, api_key=""):
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.api_key = api_key

    def complete(self, messages, json_mode=False):
        if not self.model:
            return "No model set. Open settings and choose a model."
        if not self.api_key:
            return "No API key set. Open settings and add your key."
        url = self.base_url + "/chat/completions"
        body = {
            "model": self.model,
            "messages": messages,
            "temperature": 0.3,
        }
        if json_mode:
            body["response_format"] = {"type": "json_object"}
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

    def stream(self, messages, json_mode=False):
        if not self.model:
            yield "No model set. Open settings and choose a model."
            return
        if not self.api_key:
            yield "No API key set. Open settings and add your key."
            return
        url = self.base_url + "/chat/completions"
        body = {
            "model": self.model,
            "messages": messages,
            "temperature": 0.3,
            "stream": True,
        }
        if json_mode:
            body["response_format"] = {"type": "json_object"}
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
                for raw in resp:
                    line = raw.decode("utf-8", errors="replace").strip()
                    if not line or not line.startswith("data:"):
                        continue
                    payload = line[5:].strip()
                    if payload == "[DONE]":
                        break
                    try:
                        data = json.loads(payload)
                    except json.JSONDecodeError:
                        continue
                    choices = data.get("choices") or []
                    if not choices:
                        continue
                    delta = choices[0].get("delta", {}).get("content")
                    if delta:
                        yield delta
        except urllib.error.HTTPError as e:
            try:
                detail = e.read().decode("utf-8")
            except Exception:  # noqa: BLE001
                detail = str(e)
            yield f"API error {e.code}: {detail}"
        except urllib.error.URLError as e:
            yield f"Could not reach API: {e.reason}"
        except Exception as e:  # noqa: BLE001
            yield f"API error: {e}"
