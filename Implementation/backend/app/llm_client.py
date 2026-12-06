# backend/app/llm_client.py
import os
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any, Dict, List

from dotenv import load_dotenv
from openai import OpenAI

# Load backend/.env
BACKEND_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BACKEND_DIR / ".env")

# Available KIT models (display name -> API model identifier)
KIT_MODEL_ENDPOINTS = {
    "KIT-QWEN3-235b": os.getenv("KIT-QWEN3-235b-a22b-instruct-MODEL"),
    "KIT-GPT-OSS-120b": os.getenv("KIT-GPT-OSS-120b-MODEL"),
    "KIT-MIXTRAL-8x22b": os.getenv("KIT-MIXTRAL-8x22b-MODEL"),
    "KIT-MINIMAX-M2-229b": os.getenv("KIT-MINIMAX-M2-229b-MODEL"),
    "AZURE-GPT-5": os.getenv("AZURE-GPT-5-MODEL"),
    "AZURE-GPT-5-MINI": os.getenv("AZURE-GPT-5-MINI-MODEL"),
    "AZURE-GPT-5-NANO": os.getenv("AZURE-GPT-5-NANO-MODEL"),
    "AZURE-GPT-5.1": os.getenv("AZURE-GPT-5.1-MODEL"),
}

OPENAI_MODEL_PREFIX = "openai:"


def get_openai_text_model() -> str:
    model = (
        os.getenv("OPENAI_TEXT_MODEL")
        or os.getenv("OPENAI_OCR_MODEL")
        or "gpt-5.1"
    )
    model = (model or "").strip()
    return model or "gpt-5.1"


def get_openai_model_id() -> str:
    return f"{OPENAI_MODEL_PREFIX}{get_openai_text_model()}"


def get_openai_mini_model() -> str:
    model = (os.getenv("OPENAI_MINI_MODEL") or "gpt-5-mini").strip()
    return model or "gpt-5-mini"


def get_openai_mini_model_id() -> str:
    return f"{OPENAI_MODEL_PREFIX}{get_openai_mini_model()}"



def get_available_models():
    return tuple(
        endpoint for endpoint in KIT_MODEL_ENDPOINTS.values() if endpoint
    )


class LLMClient(ABC):
    @abstractmethod
    def complete(self, prompt: str) -> str:
        raise NotImplementedError


class DummyLLMClient(LLMClient):
    def complete(self, prompt: str) -> str:
        return '{"report_id": "dummy", "items": {}}'

class OpenAILLMClient(LLMClient):
    def __init__(self, model: str | None = None):
        self.client = OpenAI(api_key=os.getenv("KIT-AI-KEY"), base_url=os.getenv("KIT_BASE_URL"))
        self.model = model or KIT_MODEL_ENDPOINTS.get("KIT-QWEN3-235b", os.getenv("KIT-QWEN3-235b-a22b-instruct-MODEL"))
        if not self.model:
            raise ValueError("Model not found")
        print(f"Using model: {self.model}")

    def complete(self, prompt: str) -> str:
        resp = self.client.responses.create(
            model=self.model,
            input=prompt,
            #reasoning={"effort": "medium"},
            #max_output_tokens=2048,
            text={"format": {"type": "text"}},
        )
        text = getattr(resp, "output_text", None)
        if text is None:

            try:
                first_output = resp.output[0]
                first_content = first_output.content[0]
                
                t = getattr(first_content.text, "value", first_content.text)
                text = str(t)
            except Exception as e:
                raise RuntimeError(f"LLM response did not contain text: {e!r}")

        return text.strip()


class OpenAIChatLLMClient(LLMClient):
    def __init__(self, model: str | None = None):
        api_key = os.getenv("OPENAI_API_KEY")
        base_url = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1")

        if not api_key:
            raise RuntimeError("OPENAI_API_KEY is not set. LLM calls will likely fail.")

        self.client = OpenAI(api_key=api_key, base_url=base_url)
        self.model = model or get_openai_text_model()
        if not self.model:
            raise ValueError("OpenAI model not found")

    def complete(self, prompt: str) -> str:
        try:
            resp = self.client.chat.completions.create(
                model=self.model,
                messages=[{"role": "user", "content": prompt}],
            )
            content = resp.choices[0].message.content
            if content is None:
                raise RuntimeError("LLM response content was None")
            return content.strip()
        except Exception as e:
            raise RuntimeError(f"OpenAI chat completion failed: {e!r}")

class KitLLMClient(LLMClient):
    """
    Client specifically for the KIT KI-Toolbox API (OpenAI-compatible).
    """
    def __init__(self, model: str | None = None):
        # Load credentials from environment or use defaults
        api_key = os.getenv("KIT-AI-KEY")
        base_url = os.getenv("KIT_BASE_URL", "https://ki-toolbox.scc.kit.edu/api/v1")
        
        if not api_key:
            print("WARNING: KIT-AI-KEY is not set. LLM calls will likely fail.")

        self.client = OpenAI(api_key=api_key, base_url=base_url)
        # Use provided model or default to GPT-OSS-120b
        self.model = model or KIT_MODEL_ENDPOINTS.get("KIT-GPT-OSS-120b", os.getenv("KIT-GPT-OSS-120b-MODEL"))
        print(f"Using model: {self.model}")
        if not self.model:
            raise ValueError("Model not found")

    @staticmethod
    def list_available_models() -> List[Dict[str, Any]]:
        """
        Query the KIT OpenAI-compatible endpoint for all available models.

        This uses the same KIT_BASE_URL and KIT-AI-KEY configuration as the
        rest of the backend and calls the `/openai/models` endpoint via the
        official OpenAI Python client.

        Returns
        -------
        List[Dict[str, Any]]
            A list of dictionaries with the most important fields:
              - id:             model identifier to use in `model=...`
              - name:           human-readable name (usually same as id)
              - url_idx:        connection slot index on KIT (e.g. 1 = local, 2 = Azure)
              - connection_type: "local" or "external"
        """
        api_key = os.getenv("KIT-AI-KEY")
        base_url = os.getenv("KIT_BASE_URL", "https://ki-toolbox.scc.kit.edu/openai")

        if not api_key:
            raise RuntimeError("KIT-AI-KEY is not set. Cannot query available models.")

        client = OpenAI(api_key=api_key, base_url=base_url)

        try:
            resp = client.models.list()
        except Exception as e:
            raise RuntimeError(f"Failed to list models from KIT OpenAI endpoint: {e!r}")

        models: List[Dict[str, Any]] = []

        # The KIT gateway wraps OpenAI models in an object with fields:
        #   id, name, urlIdx, connection_type, openai={...}
        for m in getattr(resp, "data", []):
            mid = getattr(m, "id", None)
            name = getattr(m, "name", mid)

            # Try to be robust to slight schema differences
            openai_meta = getattr(m, "openai", None)
            url_idx = None
            connection_type = None

            if openai_meta is not None:
                url_idx = getattr(openai_meta, "urlIdx", None)
                connection_type = getattr(openai_meta, "connection_type", None)

            if url_idx is None:
                url_idx = getattr(m, "urlIdx", None)
            if connection_type is None:
                connection_type = getattr(m, "connection_type", None)

            models.append(
                {
                    "id": mid,
                    "name": name,
                    "url_idx": url_idx,
                    "connection_type": connection_type,
                }
            )

        return models

    def complete(self, prompt: str, temperature: float = 1.0) -> str:
        try:
            # The KIT API expects standard OpenAI chat completion format
            resp = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "user", "content": prompt}
                ],
                temperature=temperature,

            )
            
            # Extract content safely
            content = resp.choices[0].message.content
            if content is None:
                raise RuntimeError("LLM response content was None")
                
            return content.strip()
            
        except Exception as e:
            raise RuntimeError(f"KIT LLM completion failed: {e!r}")


class KitVisionClient:
    """
    Lightweight client for vision-enabled KIT models (OpenAI-compatible).
    """

    def __init__(self, model: str | None = None):
        api_key = os.getenv("KIT-AI-KEY")
        base_url = os.getenv("KIT_BASE_URL", "https://ki-toolbox.scc.kit.edu/api/v1")

        if not api_key:
            raise RuntimeError("KIT-AI-KEY is not set. Vision calls will likely fail.")

        self.client = OpenAI(api_key=api_key, base_url=base_url)
        self.model = model or KIT_MODEL_ENDPOINTS.get(
            "KIT-GPT-OSS-120b",
            os.getenv("KIT-GPT-OSS-120b-MODEL"),
        )
        if not self.model:
            raise ValueError("Vision model not found")

    def extract_text_from_image(
        self,
        image_data_url: str,
        prompt: str,
        max_tokens: int = 4096,
    ) -> str:
        try:
            messages = [
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": prompt},
                        {"type": "image_url", "image_url": {"url": image_data_url}},
                    ],
                }
            ]
            model_name = (self.model or "").lower()
            allow_legacy_fallback = not model_name.startswith("gpt-5")
            try:
                resp = self.client.chat.completions.create(
                    model=self.model,
                    messages=messages,
                    temperature=0,
                    max_completion_tokens=max_tokens,
                )
            except Exception as e:
                if "max_completion_tokens" not in str(e):
                    raise
                if not allow_legacy_fallback:
                    raise
                resp = self.client.chat.completions.create(
                    model=self.model,
                    messages=messages,
                    temperature=0,
                    max_tokens=max_tokens,
                )
            content = resp.choices[0].message.content
            if content is None:
                raise RuntimeError("Vision response content was None")
            return str(content).strip()
        except Exception as e:
            raise RuntimeError(f"KIT vision request failed: {e!r}")


class OpenAIVisionClient:
    """
    Vision client for OpenAI-hosted models (OpenAI-compatible).
    """

    def __init__(self, model: str | None = None):
        api_key = os.getenv("OPENAI_API_KEY")
        base_url = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1")

        if not api_key:
            raise RuntimeError("OPENAI_API_KEY is not set. Vision calls will likely fail.")

        self.client = OpenAI(api_key=api_key, base_url=base_url)
        self.model = model or os.getenv("OPENAI_OCR_MODEL") or os.getenv("OPENAI_MINI_MODEL") or "gpt-5-mini"
        if not self.model:
            raise ValueError("OpenAI vision model not found")

    def extract_text_from_image(
        self,
        image_data_url: str,
        prompt: str,
        max_tokens: int = 4096,
    ) -> str:
        try:
            messages = [
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": prompt},
                        {"type": "image_url", "image_url": {"url": image_data_url}},
                    ],
                }
            ]
            try:
                resp = self.client.chat.completions.create(
                    model=self.model,
                    messages=messages,
                    max_completion_tokens=max_tokens,
                )
            except Exception as e:
                if "max_completion_tokens" not in str(e):
                    raise
                resp = self.client.chat.completions.create(
                    model=self.model,
                    messages=messages,
                    max_tokens=max_tokens,
                )
            content = resp.choices[0].message.content
            if content is None:
                raise RuntimeError("Vision response content was None")
            return str(content).strip()
        except Exception as e:
            raise RuntimeError(f"OpenAI vision request failed: {e!r}")
