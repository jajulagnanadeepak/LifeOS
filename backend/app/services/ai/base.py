"""Provider-neutral AI types: messages, results, tool calls, errors and the provider protocol.

Concrete providers live in sibling modules (groq.py, gemini.py); `provider.py` selects one from
settings. Nothing here performs network I/O.
"""

from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Any, Literal, Protocol


@dataclass(frozen=True)
class ToolCall:
    """A function call requested by the model. `arguments` is the raw JSON string it produced."""

    id: str
    name: str
    arguments: str


@dataclass(frozen=True)
class ToolSpec:
    """A function the model may call. `parameters` is a JSON Schema object."""

    name: str
    description: str
    parameters: dict[str, Any]


@dataclass(frozen=True)
class ChatMessage:
    role: str  # "user" | "assistant" | "tool"
    content: str
    # Set on an assistant message that requested tools, and on the matching "tool" result messages.
    tool_calls: tuple[ToolCall, ...] = ()
    tool_call_id: str | None = None
    name: str | None = None


@dataclass
class AIResult:
    text: str
    model: str
    input_tokens: int | None = None
    output_tokens: int | None = None
    finish_reason: str | None = None
    tool_calls: list[ToolCall] = field(default_factory=list)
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
ToolChoice = Literal["auto", "none", "required"]


class AIProvider(Protocol):
    name: str
    model: str
    # Capabilities, so callers never send a request a provider can't serve.
    supports_tools: bool
    supports_embeddings: bool

    def is_configured(self) -> bool: ...
    def generate(
        self,
        messages: list[ChatMessage],
        *,
        system: str | None = None,
        json_schema: dict[str, Any] | None = None,
        temperature: float = 0.4,
        max_output_tokens: int = 2048,
        tools: list[ToolSpec] | None = None,
        tool_choice: ToolChoice = "auto",
    ) -> AIResult: ...
    def stream(
        self,
        messages: list[ChatMessage],
        *,
        system: str | None = None,
        temperature: float = 0.4,
        max_output_tokens: int = 2048,
        tools: list[ToolSpec] | None = None,
        tool_choice: ToolChoice = "auto",
    ) -> Iterator[str | AIResult]: ...
    def embed(self, texts: list[str], task: EmbedTask = "document") -> list[list[float]]: ...


# HTTP statuses worth retrying (498 is Groq's "flex tier capacity exceeded").
RETRYABLE = {429, 498, 500, 502, 503, 504}
# A Retry-After longer than this is surfaced to the user instead of blocking a worker thread.
MAX_RETRY_WAIT_SECONDS = 5.0


def retry_after_seconds(value: str | None) -> float | None:
    if not value:
        return None
    try:
        return max(0.0, float(value))
    except ValueError:
        return None
