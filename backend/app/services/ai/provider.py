"""AI provider selection. Groq is the default chat provider; Gemini remains optional.

AI is optional: without a key every call raises AINotConfiguredError, which the API turns into a
clear 503 message. Responses are never faked.

Chat and embeddings are chosen separately because Groq has no embeddings API:
- AI_PROVIDER (groq | gemini | none) picks the chat provider.
- EMBEDDING_PROVIDER (auto | gemini | none) picks the embedding provider; "auto" uses the chat
  provider when it can embed, otherwise none (keyword search only).

Providers are synchronous: FastAPI runs sync endpoints and sync streaming iterators in its
threadpool, and the scheduler runs in a worker thread.
"""

from collections.abc import Iterator
from typing import Any

from app.core.config import get_settings
from app.services.ai.base import (
    RETRYABLE,
    AIError,
    AINotConfiguredError,
    AIProvider,
    AIProviderError,
    AIRateLimitError,
    AIResult,
    AITimeoutError,
    ChatMessage,
    EmbedTask,
    ToolCall,
    ToolSpec,
)
from app.services.ai.gemini import GeminiProvider
from app.services.ai.groq import GroqProvider

__all__ = [
    "RETRYABLE",
    "AIError",
    "AINotConfiguredError",
    "AIProvider",
    "AIProviderError",
    "AIRateLimitError",
    "AIResult",
    "AITimeoutError",
    "ChatMessage",
    "EmbedTask",
    "GeminiProvider",
    "GroqProvider",
    "NullProvider",
    "ToolCall",
    "ToolSpec",
    "get_ai_provider",
    "get_embedding_provider",
    "set_ai_provider",
]


class NullProvider:
    name = "none"
    model = "none"
    supports_tools = False
    supports_embeddings = False

    def __init__(
        self, reason: str = "AI isn't configured on this server. The rest of LifeOS works without it."
    ) -> None:
        self.reason = reason

    def is_configured(self) -> bool:
        return False

    def _raise(self) -> AINotConfiguredError:
        return AINotConfiguredError(self.reason)

    def generate(self, messages: list[ChatMessage], **_: Any) -> AIResult:
        raise self._raise()

    def stream(self, messages: list[ChatMessage], **_: Any) -> Iterator[str | AIResult]:
        raise self._raise()

    def embed(self, texts: list[str], task: EmbedTask = "document") -> list[list[float]]:
        raise self._raise()


_override: AIProvider | None = None


def _gemini() -> GeminiProvider:
    s = get_settings()
    return GeminiProvider(s.gemini_api_key, s.gemini_model, s.gemini_embedding_model)


def get_ai_provider() -> AIProvider:
    if _override is not None:
        return _override
    s = get_settings()
    if s.ai_provider == "groq":
        return GroqProvider(
            s.groq_api_key, s.groq_model, base_url=s.groq_base_url, reasoning_effort=s.groq_reasoning_effort
        )
    if s.ai_provider == "gemini":
        return _gemini()
    return NullProvider()


def get_embedding_provider() -> AIProvider:
    """The provider used for document/note embeddings (semantic search)."""
    if _override is not None:
        return _override
    s = get_settings()
    if s.embedding_provider == "gemini":
        return _gemini()
    if s.embedding_provider == "auto":
        chat = get_ai_provider()
        if chat.supports_embeddings:
            return chat
    return NullProvider("Semantic search isn't configured; keyword search is used instead.")


def set_ai_provider(provider: AIProvider | None) -> None:
    """Test hook: replaces the provider (None restores the configured one)."""
    global _override
    _override = provider
