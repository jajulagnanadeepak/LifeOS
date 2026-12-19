"""AI provider abstraction (Gemini first). AI is optional: without a key every call raises
AINotConfiguredError, which the API turns into a clear 503 message. Responses are never faked.

The provider is synchronous: FastAPI runs sync endpoints and sync streaming iterators in its
threadpool, and the scheduler runs in a worker thread.
"""

import json
import time
from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Any, Literal, Protocol

import httpx

from app.core.config import get_settings
from app.core.logging import get_logger

log = get_logger(__name__)


@dataclass(frozen=True)
class ChatMessage:
    role: str  # "user" | "assistant"
    content: str


@dataclass
class AIResult:
    text: str
    model: str
    input_tokens: int | None = None
    output_tokens: int | None = None
    finish_reason: str | None = None
    raw: dict[str, Any] = field(default_factory=dict, repr=False)


class AIError(Exception):
    status_code = 502
    code = "ai_error"

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class AINotConfiguredError(AIError):
    status_code = 503
    code = "ai_not_configured"


class AIRateLimitError(AIError):
    status_code = 429
    code = "ai_rate_limited"


class AITimeoutError(AIError):
    status_code = 504
    code = "ai_timeout"


class AIProviderError(AIError):
    status_code = 502
    code = "ai_provider_error"


EmbedTask = Literal["document", "query"]


class AIProvider(Protocol):
    name: str
    model: str

    def is_configured(self) -> bool: ...
    def generate(
        self,
        messages: list[ChatMessage],
        *,
        system: str | None = None,
        json_schema: dict[str, Any] | None = None,
        temperature: float = 0.4,
        max_output_tokens: int = 2048,
    ) -> AIResult: ...
    def stream(
        self,
        messages: list[ChatMessage],
        *,
        system: str | None = None,
        temperature: float = 0.4,
        max_output_tokens: int = 2048,
    ) -> Iterator[str | AIResult]: ...
    def embed(self, texts: list[str], task: EmbedTask = "document") -> list[list[float]]: ...


RETRYABLE = {429, 500, 502, 503, 504}


class GeminiProvider:
    name = "gemini"
    _base = "https://generativelanguage.googleapis.com/v1beta/models"

    def __init__(self, api_key: str | None, model: str, embedding_model: str) -> None:
        self.api_key = api_key
        self.model = model
        self.embedding_model = embedding_model

    def is_configured(self) -> bool:
        return bool(self.api_key)

    # -- transport --------------------------------------------------------
    def _headers(self) -> dict[str, str]:
        if not self.api_key:
            raise AINotConfiguredError("AI isn't configured. Add GEMINI_API_KEY on the server to enable it.")
        return {"x-goog-api-key": self.api_key, "Content-Type": "application/json"}

    def _post(self, url: str, body: dict[str, Any]) -> dict[str, Any]:
        s = get_settings()
        headers = self._headers()
        last: AIError | None = None
        for attempt in range(s.ai_max_retries + 1):
            try:
                with httpx.Client(timeout=s.ai_timeout_seconds) as client:
                    resp = client.post(url, headers=headers, json=body)
            except httpx.TimeoutException:
                last = AITimeoutError("The AI provider took too long to respond. Please try again.")
            except httpx.HTTPError as exc:
                last = AIProviderError(f"Couldn't reach the AI provider ({type(exc).__name__}).")
            else:
                if resp.status_code == 200:
                    return resp.json()  # type: ignore[no-any-return]
                last = self._error_for(resp)
                if resp.status_code not in RETRYABLE:
                    raise last
                retry_after = resp.headers.get("retry-after")
                if retry_after and retry_after.isdigit() and int(retry_after) > 5:
                    raise last
            if attempt < s.ai_max_retries:
                time.sleep(0.5 * (3**attempt))
        assert last is not None
        raise last

    @staticmethod
    def _error_for(resp: httpx.Response) -> AIError:
        try:
            detail = resp.json().get("error", {}).get("message", "")
        except ValueError:
            detail = ""
        log.warning("ai_provider_http_error", status=resp.status_code)
        if resp.status_code == 429:
            return AIRateLimitError("The AI provider's rate limit was reached. Wait a moment and try again.")
        if resp.status_code in (401, 403):
            return AIProviderError("The AI provider rejected the API key. Check GEMINI_API_KEY on the server.")
        if resp.status_code == 400:
            return AIProviderError(f"The AI provider rejected the request{': ' + detail[:200] if detail else ''}.")
        return AIProviderError(f"The AI provider returned an error ({resp.status_code}). Please try again.")

    # -- helpers ----------------------------------------------------------
    @staticmethod
    def _contents(messages: list[ChatMessage]) -> list[dict[str, Any]]:
        return [
            {"role": "model" if m.role == "assistant" else "user", "parts": [{"text": m.content}]} for m in messages
        ]

    def _body(
        self,
        messages: list[ChatMessage],
        system: str | None,
        temperature: float,
        max_output_tokens: int,
        json_schema: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        config: dict[str, Any] = {"temperature": temperature, "maxOutputTokens": max_output_tokens}
        if json_schema is not None:
            config["responseMimeType"] = "application/json"
            config["responseSchema"] = json_schema
        body: dict[str, Any] = {"contents": self._contents(messages), "generationConfig": config}
        if system:
            body["systemInstruction"] = {"parts": [{"text": system}]}
        return body

    def _parse(self, data: dict[str, Any]) -> AIResult:
        if data.get("promptFeedback", {}).get("blockReason"):
            raise AIProviderError("The provider's safety filters blocked this request.")
        cand = (data.get("candidates") or [{}])[0]
        parts = cand.get("content", {}).get("parts", [])
        usage = data.get("usageMetadata", {})
        return AIResult(
            text="".join(p.get("text", "") for p in parts if not p.get("thought")),
            model=data.get("modelVersion", self.model),
            input_tokens=usage.get("promptTokenCount"),
            output_tokens=usage.get("candidatesTokenCount"),
            finish_reason=cand.get("finishReason"),
            raw=data,
        )

    # -- API --------------------------------------------------------------
    def generate(
        self,
        messages: list[ChatMessage],
        *,
        system: str | None = None,
        json_schema: dict[str, Any] | None = None,
        temperature: float = 0.4,
        max_output_tokens: int = 2048,
    ) -> AIResult:
        body = self._body(messages, system, temperature, max_output_tokens, json_schema)
        result = self._parse(self._post(f"{self._base}/{self.model}:generateContent", body))
        if not result.text.strip():
            raise AIProviderError("The AI provider returned an empty response. Please try again.")
        return result

    def stream(
        self,
        messages: list[ChatMessage],
        *,
        system: str | None = None,
        temperature: float = 0.4,
        max_output_tokens: int = 2048,
    ) -> Iterator[str | AIResult]:
        s = get_settings()
        headers = self._headers()
        body = self._body(messages, system, temperature, max_output_tokens)
        url = f"{self._base}/{self.model}:streamGenerateContent?alt=sse"
        text_parts: list[str] = []
        last: dict[str, Any] = {}
        try:
            with (
                httpx.Client(timeout=s.ai_timeout_seconds) as client,
                client.stream("POST", url, headers=headers, json=body) as resp,
            ):
                if resp.status_code != 200:
                    resp.read()
                    raise self._error_for(resp)
                for line in resp.iter_lines():
                    if not line.startswith("data:"):
                        continue
                    try:
                        data = json.loads(line[5:].strip())
                    except ValueError:
                        continue
                    last = data
                    piece = self._parse(data).text
                    if piece:
                        text_parts.append(piece)
                        yield piece
        except httpx.TimeoutException as exc:
            raise AITimeoutError("The AI provider took too long to respond. Please try again.") from exc
        except httpx.HTTPError as exc:
            raise AIProviderError(f"Couldn't reach the AI provider ({type(exc).__name__}).") from exc
        final = self._parse(last) if last else AIResult(text="", model=self.model)
        final.text = "".join(text_parts)
        if not final.text.strip():
            raise AIProviderError("The AI provider returned an empty response. Please try again.")
        yield final

    def embed(self, texts: list[str], task: EmbedTask = "document") -> list[list[float]]:
        from app.models.knowledge import EMBEDDING_DIM

        task_type = "RETRIEVAL_DOCUMENT" if task == "document" else "RETRIEVAL_QUERY"
        out: list[list[float]] = []
        for i in range(0, len(texts), 100):
            batch = texts[i : i + 100]
            body = {
                "requests": [
                    {
                        "model": f"models/{self.embedding_model}",
                        "content": {"parts": [{"text": t[:8000]}]},
                        "taskType": task_type,
                        "outputDimensionality": EMBEDDING_DIM,
                    }
                    for t in batch
                ]
            }
            data = self._post(f"{self._base}/{self.embedding_model}:batchEmbedContents", body)
            vectors = [e.get("values", []) for e in data.get("embeddings", [])]
            if len(vectors) != len(batch) or any(len(v) != EMBEDDING_DIM for v in vectors):
                raise AIProviderError("The AI provider returned unexpected embeddings.")
            out.extend(vectors)
        return out


class NullProvider:
    name = "none"
    model = "none"

    def is_configured(self) -> bool:
        return False

    def _raise(self) -> AINotConfiguredError:
        return AINotConfiguredError("AI isn't configured on this server. The rest of LifeOS works without it.")

    def generate(self, messages: list[ChatMessage], **_: Any) -> AIResult:
        raise self._raise()

    def stream(self, messages: list[ChatMessage], **_: Any) -> Iterator[str | AIResult]:
        raise self._raise()

    def embed(self, texts: list[str], task: EmbedTask = "document") -> list[list[float]]:
        raise self._raise()


_override: AIProvider | None = None


def get_ai_provider() -> AIProvider:
    if _override is not None:
        return _override
    s = get_settings()
    if s.ai_provider == "gemini":
        return GeminiProvider(s.gemini_api_key, s.gemini_model, s.gemini_embedding_model)
    return NullProvider()


def set_ai_provider(provider: AIProvider | None) -> None:
    """Test hook: replaces the provider (None restores the configured one)."""
    global _override
    _override = provider
