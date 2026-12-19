"""Configurable OpenAI-compatible chat adapter for Ollama, Groq and Gemini."""
import json
import os
import time
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError

class ModelError(RuntimeError):
    pass

class ChatModel:
    def __init__(self):
        self.provider = os.getenv("LLM_PROVIDER", "ollama").lower()
        self.model = os.getenv("LLM_MODEL", "").strip()
        if not self.model:
            raise ModelError("Set LLM_MODEL to an installed or available tool-capable model.")
        if self.provider == "ollama":
            self.url = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434").rstrip("/")
            if not self.url.endswith("/v1"):
                self.url += "/v1"
            self.key = None
        elif self.provider == "groq":
            self.url = "https://api.groq.com/openai/v1"
            self.key = os.getenv("GROQ_API_KEY")
            if not self.key:
                raise ModelError("Set GROQ_API_KEY locally.")
        elif self.provider == "gemini":
            self.url = "https://generativelanguage.googleapis.com/v1beta/openai"
            self.key = os.getenv("GEMINI_API_KEY")
            if not self.key:
                raise ModelError("Set GEMINI_API_KEY locally.")
        else:
            raise ModelError("LLM_PROVIDER must be ollama, groq, or gemini.")

    
    def chat(self, messages, tools):
        payload = {"model": self.model, "messages": messages, "tools": tools,
                   "tool_choice": "auto", "temperature": 0, "max_tokens": 2048, "stream": False}
        headers = {
            "Content-Type": "application/json",
            "User-Agent": "agentic-procurement/1.0"
        }
        if self.key:
            headers["Authorization"] = "Bearer " + self.key

        req = Request(self.url + "/chat/completions", data=json.dumps(payload).encode(), headers=headers)
        start = time.monotonic()

        try:
            with urlopen(req, timeout=60) as response:
                result = json.loads(response.read())
            message = result["choices"][0]["message"]

        except HTTPError as exc:
            error_body = exc.read().decode("utf-8", errors="replace")
            raise ModelError(
                f"HTTP {exc.code}: {error_body[:1500]}"
            ) from None

        except (URLError, TimeoutError, OSError, ValueError, KeyError, IndexError, TypeError):
            raise ModelError("Model endpoint unavailable or returned an invalid response.") from None

        return message, {
            "model": self.model,
            "provider": self.provider,
            "latency_ms": round((time.monotonic()-start)*1000),
            "usage": result.get("usage") or {}
        }
