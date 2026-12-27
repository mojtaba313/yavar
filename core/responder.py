"""Responder: turns a user message into a reply.

It keeps a rolling memory so the model has context without growing forever:
- recent: the last few raw messages.
- summary: a list of short bullet lines for older turns.
- pinned_facts: facts that must never be forgotten.

The model is asked to return JSON with reply + summary + pinned_facts.
If that fails, we fall back to plain text and keep the old memory.
"""

import json
import re

from core.config import Config, DEFAULT_SYSTEM_PROMPT, DEFAULT_FALLBACK_PROMPT
from core.providers import OllamaProvider, OpenAICompatibleProvider

MAX_RECENT = 10
MAX_SUMMARY_LINES = 12
MAX_SUMMARY_CHARS = 600

_SYSTEM_PROMPT = DEFAULT_SYSTEM_PROMPT


def _strip_fences(text):
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```[a-zA-Z]*\n?", "", text)
        text = re.sub(r"\n?```$", "", text)
    return text.strip()


class Responder:
    def __init__(self, config=None):
        self.config = config if config is not None else Config()
        self.provider = self._build_provider()
        self.recent = []          # list of {role, content}
        self.summary = []         # list of short lines
        self.pinned_facts = []    # list of facts, never trimmed
        self._last_summary = []

    def _build_provider(self):
        if self.config.provider == "ollama":
            s = self.config.section("ollama")
            return OllamaProvider(s.get("base_url", ""), s.get("model", ""))
        s = self.config.section("openai")
        return OpenAICompatibleProvider(
            s.get("base_url", ""), s.get("model", ""), s.get("api_key", "")
        )

    def reload(self):
        self.provider = self._build_provider()

    def clear(self):
        self.recent = []
        self.summary = []
        self.pinned_facts = []
        self._last_summary = []

    def sync_history(self, messages):
        """Rebuild recent history from chat messages (e.g. after delete)."""
        recent = []
        for item in messages:
            role = item.get("role")
            content = item.get("content") or item.get("text", "")
            if role in ("user", "assistant") and str(content).strip():
                recent.append({"role": role, "content": content})
        self.recent = recent[-MAX_RECENT:]

    def get_response(self, user_message: str) -> str:
        self.recent.append({"role": "user", "content": user_message})

        messages = self._build_messages()
        raw = self.provider.complete(messages, json_mode=True)

        reply, memory_ok, new_summary, new_facts = self._finalize(user_message, raw)

        if memory_ok:
            if new_summary is not None:
                self.summary = self._trim_summary(new_summary)
            if new_facts:
                for f in new_facts:
                    if f and f not in self.pinned_facts:
                        self.pinned_facts.append(f)

        self.recent.append({"role": "assistant", "content": reply})
        self._trim_recent()
        return reply

    def get_response_stream(self, user_message: str):
        self.recent.append({"role": "user", "content": user_message})

        messages = self._build_messages()
        accumulated = ""
        streamed_reply = ""
        error = False
        try:
            for chunk in self.provider.stream(messages, json_mode=True):
                accumulated += chunk
                low = accumulated.strip().lower()
                if low and not low.startswith("{") and ("error" in low or "could not reach" in low):
                    error = True
                    break
                new_reply = self._extract_reply(accumulated)
                if new_reply is not None and len(new_reply) > len(streamed_reply):
                    delta = new_reply[len(streamed_reply):]
                    streamed_reply = new_reply
                    yield ("chunk", delta)
        except Exception as e:  # noqa: BLE001
            error = True
            accumulated = f"Error: {e}"

        if error:
            msg = accumulated.strip() or "Sorry, I could not reply."
            self.recent.append({"role": "assistant", "content": msg})
            self._trim_recent()
            yield ("error", msg)
            yield ("done", msg)
            return

        reply, memory_ok, new_summary, new_facts = self._finalize(user_message, accumulated)

        if memory_ok:
            if new_summary is not None:
                self.summary = self._trim_summary(new_summary)
            if new_facts:
                for f in new_facts:
                    if f and f not in self.pinned_facts:
                        self.pinned_facts.append(f)

        self.recent.append({"role": "assistant", "content": reply})
        self._trim_recent()

        if reply != streamed_reply:
            yield ("replace", reply)
        yield ("done", reply)

    def _extract_reply(self, text):
        m = re.search(r'"reply"\s*:\s*"', text or "")
        if not m:
            return None
        i = m.end()
        out = []
        esc = False
        while i < len(text):
            c = text[i]
            if esc:
                if c == "n":
                    out.append("\n")
                elif c == "t":
                    out.append("\t")
                elif c == "r":
                    out.append("\r")
                elif c == '"':
                    out.append('"')
                elif c == "\\":
                    out.append("\\")
                else:
                    out.append(c)
                esc = False
            else:
                if c == "\\":
                    esc = True
                elif c == '"':
                    return "".join(out)
                else:
                    out.append(c)
            i += 1
        return "".join(out)

    def _finalize(self, user_message, raw):
        reply, new_summary, new_facts = self._parse(raw)
        json_parsed = reply is not None

        memory_ok = False
        if reply is not None and self._reply_ok(reply, user_message):
            memory_ok = True
        else:
            reply = None
            new_summary = None
            new_facts = None

        # Fallback 1: usable raw text (plain-text models), keep old memory.
        if (reply is None and not json_parsed and raw and raw.strip()
                and "error" not in raw.lower()[:20]):
            candidate = raw.strip()
            if self._reply_ok(candidate, user_message) and not self._contaminated(candidate):
                reply = candidate

        # Fallback 2: retry with a simple prompt, no JSON.
        if reply is None:
            simple_system = self.config.fallback_prompt
            simple = [{"role": "system", "content": simple_system},
                      {"role": "user", "content": user_message}]
            raw2 = self.provider.complete(simple)
            candidate = raw2.strip() if raw2 else ""
            if candidate and self._reply_ok(candidate, user_message):
                reply = candidate
            else:
                simple2 = [{"role": "system", "content": simple_system},
                           {"role": "user", "content": user_message}]
                raw3 = self.provider.complete(simple2)
                candidate3 = raw3.strip() if raw3 else ""
                if candidate3 and self._reply_ok(candidate3, user_message):
                    reply = candidate3
                else:
                    reply = candidate or candidate3 or "Sorry, I could not reply."

        return reply, memory_ok, new_summary, new_facts

    def _has_persian(self, text):
        return any(
            ("\u0600" <= c <= "\u06FF") or ("\u0750" <= c <= "\u077F")
            or ("\u08A0" <= c <= "\u08FF") or ("\uFB50" <= c <= "\uFDFF")
            or ("\uFE70" <= c <= "\uFEFF")
            for c in (text or "")
        )

    def _has_cyrillic(self, text):
        return any("\u0400" <= c <= "\u04FF" for c in (text or ""))

    def _has_cjk(self, text):
        return any("\u4E00" <= c <= "\u9FFF" for c in (text or ""))

    def _reply_ok(self, reply, user):
        if not reply or not str(reply).strip():
            return False
        r = str(reply).strip()
        u = str(user).strip()
        if r == u:
            return False
        if u and u in r and len(r) < len(u) + 40:
            return False
        if "Summary of earlier conversation" in r or "Pinned facts" in r:
            return False
        return True

    def _contaminated(self, text):
        t = text or ""
        return (
            "Summary of earlier conversation" in t
            or "Pinned facts" in t
            or "You are Yavar" in t
        )

    def _build_messages(self):
        messages = [{"role": "system", "content": self.config.system_prompt}]
        if self.pinned_facts:
            messages.append({
                "role": "system",
                "content": "Pinned facts (never forget):\n" + "\n".join("- " + f for f in self.pinned_facts),
            })
        if self.summary:
            messages.append({
                "role": "system",
                "content": "Summary of earlier conversation:\n" + "\n".join("- " + s for s in self.summary),
            })
        messages.extend(self.recent)
        return messages

    def _parse(self, raw):
        """Return (reply, summary_list_or_None, pinned_facts_list_or_None)."""
        if not raw:
            return None, None, None
        text = _strip_fences(raw)
        try:
            data = json.loads(text)
        except (json.JSONDecodeError, ValueError):
            return None, None, None
        if not isinstance(data, dict):
            return None, None, None
        reply = data.get("reply")
        if not isinstance(reply, str) or not reply.strip():
            return None, None, None
        summary = data.get("summary", [])
        if not isinstance(summary, list):
            summary = []
        summary = [str(x).strip() for x in summary if str(x).strip()]
        facts = data.get("pinned_facts", [])
        if not isinstance(facts, list):
            facts = []
        facts = [str(x).strip() for x in facts if str(x).strip()]
        return reply.strip(), summary, facts

    def _trim_summary(self, lines):
        out = []
        total = 0
        for line in lines:
            if len(out) >= MAX_SUMMARY_LINES:
                break
            if total + len(line) > MAX_SUMMARY_CHARS:
                break
            out.append(line)
            total += len(line)
        return out

    def _trim_recent(self):
        if len(self.recent) > MAX_RECENT:
            self.recent = self.recent[-MAX_RECENT:]