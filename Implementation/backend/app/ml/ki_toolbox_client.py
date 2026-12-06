"""KIT OpenAI-compatible client with explicit model capabilities.

Aliases verified against SCC documentation on 2026-09-21. No automatic model
or provider fallback: an evaluation must keep its selected model.
"""
import json
import math
import os
import socket
import threading
import urllib.error
import urllib.parse
import urllib.request

KI_TOOLBOX_MODEL_DEFAULT = "alias.medium-local"
KI_TOOLBOX_EMBEDDING_MODEL_DEFAULT = "kit.qwen3-embedding-8b"
KI_TOOLBOX_BASE_URL_DEFAULT = "https://ki-toolbox.scc.kit.edu/api"
KI_TOOLBOX_TIMEOUT_DEFAULT = 300


class KiToolboxError(RuntimeError):
    """Diagnostic safe for the UI: never includes token, prompt or server body."""


class KiToolboxClient:
    def __init__(self):
        self.api_key = os.getenv("KI_TOOLBOX_API_KEY", "").strip()
        self.base_url = os.getenv("KI_TOOLBOX_BASE_URL", KI_TOOLBOX_BASE_URL_DEFAULT).strip().rstrip("/")
        self.embedding_base_url = os.getenv("KI_TOOLBOX_EMBEDDING_BASE_URL", self.base_url).strip().rstrip("/")
        for url in (self.base_url, self.embedding_base_url):
            parsed = urllib.parse.urlsplit(url)
            if parsed.scheme not in {"http", "https"} or not parsed.hostname or parsed.query or parsed.fragment or parsed.username:
                raise ValueError("KI-Toolbox base URL must be an HTTP(S) URL without credentials/query/fragment.")
        if not self.api_key and urllib.parse.urlsplit(self.base_url).hostname not in {"localhost", "127.0.0.1", "::1"}:
            raise KiToolboxError("KI_TOOLBOX_API_KEY fehlt.")
        self.model = os.getenv("KI_TOOLBOX_MODEL", KI_TOOLBOX_MODEL_DEFAULT).strip()
        if not self.model:
            raise ValueError("KI_TOOLBOX_MODEL darf nicht leer sein.")
        self.timeout = int(os.getenv("KI_TOOLBOX_TIMEOUT", "").strip() or KI_TOOLBOX_TIMEOUT_DEFAULT)
        self.thinking_style = os.getenv("KI_TOOLBOX_THINKING_STYLE", "auto").strip().lower()
        if self.thinking_style not in {"auto", "omit", "qwen", "thinking"}:
            raise ValueError("KI_TOOLBOX_THINKING_STYLE muss auto, omit, qwen oder thinking sein.")
        self.json_mode = os.getenv("KI_TOOLBOX_JSON_MODE", "json_object").strip().lower()
        if self.json_mode not in {"json_object", "prompt"}:
            raise ValueError("KI_TOOLBOX_JSON_MODE muss json_object oder prompt sein.")
        self._local = threading.local()

    @property
    def last_response_metadata(self):
        return dict(getattr(self._local, "response_metadata", {}))

    def _request(self, endpoint, payload=None, *, base_url=None):
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        req = urllib.request.Request(
            f"{base_url or self.base_url}/{endpoint.lstrip('/')}",
            data=None if payload is None else json.dumps(payload).encode("utf-8"),
            headers=headers, method="GET" if payload is None else "POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as response:
                result = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            hints = {
                400: "Modellkennung und Anfrageparameter pruefen.",
                401: "API-Token fehlt, ist ungueltig oder abgelaufen.",
                403: "Zugriff auf API/Modell ist nicht freigegeben.",
                404: "API-Pfad oder Modellkennung nicht gefunden; Basis-URL und Alias pruefen.",
                422: "Anfrageparameter oder JSON-Modus werden nicht akzeptiert.",
                429: "API-Limit erreicht; spaeter erneut versuchen.",
            }
            hint = hints.get(exc.code, "KIT-Dienst oder Modell ist voruebergehend nicht verfuegbar." if exc.code >= 500 else "API-Konfiguration pruefen.")
            # Do not expose an upstream body; it may contain request contents.
            raise KiToolboxError(f"KI-Toolbox HTTP {exc.code} ({endpoint}): {hint}") from None
        except (TimeoutError, socket.timeout):
            raise KiToolboxError("KI-Toolbox Zeitlimit ueberschritten; Dienst und KI_TOOLBOX_TIMEOUT pruefen.") from None
        except urllib.error.URLError:
            raise KiToolboxError("KI-Toolbox Netzwerk-/TLS-Verbindung fehlgeschlagen; Erreichbarkeit vom Server pruefen.") from None
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise KiToolboxError("KI-Toolbox liefert kein JSON; API-Pfad oder vorgeschaltete Anmeldung pruefen.") from None
        if not isinstance(result, dict):
            raise KiToolboxError("KI-Toolbox liefert ein unerwartetes Antwortschema.")
        return result

    def list_models(self):
        result = self._request("models")
        if not isinstance(result.get("data"), list):
            raise KiToolboxError("Modellliste hat keine data-Liste.")
        return [{"id": str(row["id"]), "name": str(row.get("name", ""))}
                for row in result["data"] if isinstance(row, dict) and row.get("id")]

    def _chat_payload(self, messages, temperature, max_tokens, json_mode, enable_thinking, seed):
        payload = {"model": self.model, "messages": messages, "temperature": temperature, "stream": False}
        if max_tokens is not None:
            payload["max_tokens"] = max_tokens
        if seed is not None:
            # Without an explicit seed the gateway samples deterministically: same request, same answer.
            payload["seed"] = seed
        if json_mode and self.json_mode == "json_object":
            payload["response_format"] = {"type": "json_object"}
        style = self.thinking_style
        if style == "auto":
            style = "qwen" if self.model.lower().startswith(("kit.qwen", "qwen")) else "omit"
        if enable_thinking is not None and style == "qwen":
            payload["chat_template_kwargs"] = {"enable_thinking": enable_thinking}
        elif enable_thinking is not None and style == "thinking":
            # Explicit opt-in only; depends on the KIT gateway, not the brand name.
            payload["thinking"] = {"type": "enabled" if enable_thinking else "disabled"}
        return payload

    @staticmethod
    def _choice_content(choice):
        message = choice.get("message")
        if not isinstance(message, dict):
            raise KiToolboxError("KI-Toolbox liefert keine message.")
        if choice.get("finish_reason") in {"length", "max_tokens"}:
            raise KiToolboxError("KI-Antwort am Tokenlimit abgeschnitten. Ausgabelimit/Thinking-Konfiguration pruefen.")
        content = message.get("content")
        if isinstance(content, list):
            content = "".join(part.get("text", "") for part in content
                              if isinstance(part, dict) and part.get("type") == "text" and isinstance(part.get("text"), str))
        if not isinstance(content, str) or not content.strip():
            raise KiToolboxError("KI-Toolbox liefert keinen finalen Antworttext; Thinking-Modus und Tokenbudget pruefen.")
        return content

    def chat(self, messages, temperature=0.0, max_tokens=None, json_mode=False, enable_thinking=None, seed=None):
        self._local.response_metadata = {}
        payload = self._chat_payload(messages, temperature, max_tokens, json_mode, enable_thinking, seed)
        body = self._request("chat/completions", payload)
        choices = body.get("choices")
        if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
            raise KiToolboxError("KI-Toolbox liefert keine Chat-Auswahl (choices).")
        self._local.response_metadata = {"requested_model": self.model, "response_model": body.get("model"),
                                         "finish_reason": choices[0].get("finish_reason")}
        return self._choice_content(choices[0])

    def chat_samples(self, messages, n, temperature, seed=None, max_tokens=None, json_mode=False, enable_thinking=None):
        """Request n answers at once (OpenAI parameter n) and return the usable ones.

        Fewer than n come back if the gateway ignores n or single choices are unusable.
        """
        self._local.response_metadata = {}
        payload = self._chat_payload(messages, temperature, max_tokens, json_mode, enable_thinking, seed)
        payload["n"] = n
        body = self._request("chat/completions", payload)
        choices = body.get("choices")
        if not isinstance(choices, list):
            raise KiToolboxError("KI-Toolbox liefert keine Chat-Auswahl (choices).")
        self._local.response_metadata = {"requested_model": self.model, "response_model": body.get("model"),
                                         "choices": len(choices)}
        contents = []
        for choice in choices:
            try:
                contents.append(self._choice_content(choice))
            except (AttributeError, KiToolboxError):
                continue
        return contents

    def connection_status(self):
        try:
            self.chat([{"role": "user", "content": "Antworte nur mit OK."}], temperature=0.0,
                      max_tokens=int(os.getenv("KI_TOOLBOX_STATUS_MAX_TOKENS", "2048")), enable_thinking=False)
            return {"status": "ok", "model": self.model, "base_url": self.base_url,
                    "api_response": self.last_response_metadata}
        except (KiToolboxError, ValueError) as exc:
            return {"status": "error", "model": self.model, "details": str(exc)}

    def test_connection(self):
        return self.connection_status()["status"] == "ok"

    def embed(self, texts, model=None):
        if not texts or any(not isinstance(text, str) or not text.strip() for text in texts):
            raise ValueError("Embedding input must contain non-empty strings.")
        embedding_model = model or os.getenv("KI_TOOLBOX_EMBEDDING_MODEL", KI_TOOLBOX_EMBEDDING_MODEL_DEFAULT).strip()
        body = self._request("embeddings", {"model": embedding_model, "input": texts}, base_url=self.embedding_base_url)
        data = body.get("data")
        if not isinstance(data, list) or len(data) != len(texts):
            raise KiToolboxError("Anzahl der Embeddings stimmt nicht mit der Eingabe ueberein.")
        try:
            ordered = sorted(data, key=lambda row: int(row["index"]))
            vectors = []
            for i, row in enumerate(ordered):
                if int(row["index"]) != i or not isinstance(row["embedding"], list) or not row["embedding"]:
                    raise ValueError()
                values = [float(x) for x in row["embedding"]]
                if not all(math.isfinite(x) for x in values):
                    raise ValueError()
                vectors.append(values)
        except (KeyError, TypeError, ValueError, OverflowError):
            raise KiToolboxError("Ungueltige Embedding-Indizes oder Vektorwerte.") from None
        if len({len(v) for v in vectors}) != 1:
            raise KiToolboxError("Embedding-Dimensionen unterscheiden sich innerhalb eines Batches.")
        return vectors
