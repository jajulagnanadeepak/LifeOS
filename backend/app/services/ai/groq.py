"""Groq provider (the default): OpenAI-compatible Chat Completions at https://api.groq.com/openai/v1.

Implements chat completion, SSE streaming, conversation history, system prompts, structured JSON
(strict `json_schema` on models that support it, `json_object` otherwise), function calling,
timeouts, retries with Retry-After handling, error mapping and token-usage reporting.

Groq has no embeddings API: `supports_embeddings` is False and `embed` raises. Semantic search
then uses keyword search only, unless EMBEDDING_PROVIDER names a provider that can embed.

The API key is read from settings (GROQ_API_KEY) and is only ever sent in the Authorization
header to Groq. It is never logged or returned by any endpoint.
"""

import contextlib
import copy
import json
import time
from collections.abc import Iterator
from typing import Any

import httpx

from app.core.config import get_settings
from app.core.logging import get_logger
from app.services.ai.base import (
    MAX_RETRY_WAIT_SECONDS,
    RETRYABLE,
    AIError,
    AINotConfiguredError,
    AIProviderError,
    AIRateLimitError,
    AIResult,
    AITimeoutError,
    ChatMessage,
    EmbedTask,
    ToolCall,
    ToolChoice,
    ToolSpec,
    retry_after_seconds,
)

log = get_logger(__name__)

DEFAULT_BASE_URL = "https://api.groq.com/openai/v1"

# Models documented by Groq as supporting strict JSON Schema structured outputs (constrained decoding).
# Other models get JSON Object Mode plus the schema in the system prompt.
STRICT_JSON_MODELS = {"openai/gpt-oss-120b", "openai/gpt-oss-20b"}
# Reasoning models: accept `reasoning_effort` / `include_reasoning`, and spend completion tokens on
# reasoning before the answer, so they need extra headroom in max_completion_tokens.
REASONING_MODEL_PREFIXES = ("openai/gpt-oss",)
REASONING_HEADROOM = {"low": 1024, "medium": 3072, "high": 8192}
MAX_COMPLETION_TOKENS = 65_536


def is_reasoning_model(model: str) -> bool:
    return model.startswith(REASONING_MODEL_PREFIXES)


def strict_schema(schema: dict[str, Any]) -> dict[str, Any]:
    """Converts a plain JSON Schema into one valid for strict mode: every object lists all of its
    properties as required and sets additionalProperties: false; properties that were optional
    become nullable (the provider strips those nulls from the reply, see `drop_nulls`)."""

    def nullable(prop: dict[str, Any]) -> dict[str, Any]:
        prop = dict(prop)
        t = prop.get("type")
        if isinstance(t, str):
            prop["type"] = [t, "null"]
        elif isinstance(t, list) and "null" not in t:
            prop["type"] = [*t, "null"]
        if "enum" in prop and None not in prop["enum"]:
            prop["enum"] = [*prop["enum"], None]
        return prop

    def walk(node: Any) -> Any:
        if not isinstance(node, dict):
            return node
        node = dict(node)
        if node.get("type") == "object" or (isinstance(node.get("type"), list) and "object" in node["type"]):
            props = {k: walk(v) for k, v in (node.get("properties") or {}).items()}
            required = set(node.get("required") or [])
            node["properties"] = {k: (v if k in required else nullable(v)) for k, v in props.items()}
            node["required"] = list(props)
            node["additionalProperties"] = False
        if isinstance(node.get("items"), dict):
            node["items"] = walk(node["items"])
        for key in ("anyOf", "oneOf", "allOf"):
            if isinstance(node.get(key), list):
                node[key] = [walk(n) for n in node[key]]
        return node

    return walk(copy.deepcopy(schema))  # type: ignore[no-any-return]


def drop_nulls(value: Any) -> Any:
    """Removes null-valued keys recursively, so strict-mode output looks like optional fields."""
    if isinstance(value, dict):
        return {k: drop_nulls(v) for k, v in value.items() if v is not None}
    if isinstance(value, list):
        return [drop_nulls(v) for v in value]
    return value


class GroqProvider:
    name = "groq"
    supports_tools = True
    supports_embeddings = False

    def __init__(
        self,
        api_key: str | None,
        model: str,
        *,
        base_url: str = DEFAULT_BASE_URL,
        reasoning_effort: str = "low",
    ) -> None:
        self.api_key = api_key
        self.model = model
        self.base_url = base_url.rstrip("/")
        self.reasoning_effort = reasoning_effort

    def is_configured(self) -> bool:
        return bool(self.api_key)

    # -- transport --------------------------------------------------------
    def _headers(self) -> dict[str, str]:
        if not self.api_key:
            raise AINotConfiguredError("AI isn't configured. Add GROQ_API_KEY on the server to enable it.")
        return {"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"}

    @staticmethod
    def _backoff(attempt: int, resp: httpx.Response | None) -> float | None:
        """Seconds to wait before the next attempt, or None if waiting would take too long."""
        wait = retry_after_seconds(str(resp.headers.get("retry-after") or "")) if resp is not None else None
        if wait is None:
            return 0.5 * float(3**attempt)
        return wait if wait <= MAX_RETRY_WAIT_SECONDS else None

    def _request(self, method: str, path: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
        s = get_settings()
        headers = self._headers()
        last: AIError | None = None
        for attempt in range(s.ai_max_retries + 1):
            resp: httpx.Response | None = None
            try:
                with httpx.Client(timeout=s.ai_timeout_seconds) as client:
                    resp = client.request(method, f"{self.base_url}{path}", headers=headers, json=body)
            except httpx.TimeoutException:
                last = AITimeoutError("The AI provider took too long to respond. Please try again.")
            except httpx.HTTPError as exc:
                last = AIProviderError(f"Couldn't reach the AI provider ({type(exc).__name__}).")
            else:
                if resp.status_code == 200:
                    try:
                        return resp.json()  # type: ignore[no-any-return]
                    except ValueError:
                        last = AIProviderError("The AI provider returned an unreadable response.")
                else:
                    last = self._error_for(resp)
                    if resp.status_code not in RETRYABLE:
                        raise last
            if attempt < s.ai_max_retries:
                wait = self._backoff(attempt, resp)
                if wait is None:
                    break
                time.sleep(wait)
        assert last is not None
        raise last

    def _error_for(self, resp: httpx.Response) -> AIError:
        detail, code = "", ""
        try:
            err = resp.json().get("error", {})
            if isinstance(err, dict):
                detail = str(err.get("message") or "")
                code = str(err.get("code") or "")
        except ValueError:
            pass
        log.warning("ai_provider_http_error", provider=self.name, status=resp.status_code, code=code or None)
        status = resp.status_code
        if status == 429:
            wait = retry_after_seconds(resp.headers.get("retry-after"))
            hint = f" Try again in {int(wait) + 1} seconds." if wait else " Wait a moment and try again."
            return AIRateLimitError("The AI provider's rate limit was reached." + hint)
        if status == 498:
            return AIRateLimitError("The AI provider is at capacity right now. Please try again shortly.")
        if status in (401, 403):
            return AIProviderError("The AI provider rejected the API key. Check GROQ_API_KEY on the server.")
        if status == 404:
            return AIProviderError(
                f"The AI model '{self.model}' isn't available. Check GROQ_MODEL against Groq's model list."
            )
        if status == 413:
            return AIProviderError("The request was too large for the AI provider. Try a shorter message.")
        if status in (400, 422):
            detail = detail.strip().rstrip(".")
            return AIProviderError(f"The AI provider rejected the request{': ' + detail[:200] if detail else ''}.")
        return AIProviderError(f"The AI provider returned an error ({status}). Please try again.")

    # -- request building ---------------------------------------------------
    @staticmethod
    def _messages(messages: list[ChatMessage], system: str | None) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = [{"role": "system", "content": system}] if system else []
        for m in messages:
            if m.role == "tool":
                out.append({"role": "tool", "tool_call_id": m.tool_call_id, "name": m.name, "content": m.content})
            elif m.role == "assistant" and m.tool_calls:
                out.append(
                    {
                        "role": "assistant",
                        "content": m.content or None,
                        "tool_calls": [
                            {"id": c.id, "type": "function", "function": {"name": c.name, "arguments": c.arguments}}
                            for c in m.tool_calls
                        ],
                    }
                )
            else:
                out.append({"role": "assistant" if m.role == "assistant" else "user", "content": m.content})
        return out

    def _body(
        self,
        messages: list[ChatMessage],
        *,
        system: str | None,
        temperature: float,
        max_output_tokens: int,
        json_schema: dict[str, Any] | None = None,
        json_mode: str = "strict",
        tools: list[ToolSpec] | None = None,
        tool_choice: ToolChoice = "auto",
        stream: bool = False,
    ) -> dict[str, Any]:
        reasoning = is_reasoning_model(self.model)
        if json_schema is not None and json_mode == "object":
            # JSON Object Mode: the schema goes in the prompt (the word "JSON" must appear in it).
            system = (system + "\n\n" if system else "") + (
                "Respond with only a JSON object that matches this JSON Schema:\n" + json.dumps(json_schema)
            )
        headroom = REASONING_HEADROOM.get(self.reasoning_effort, 1024) if reasoning else 0
        body: dict[str, Any] = {
            "model": self.model,
            "messages": self._messages(messages, system),
            "temperature": temperature,
            "max_completion_tokens": min(max_output_tokens + headroom, MAX_COMPLETION_TOKENS),
            "stream": stream,
        }
        if reasoning:
            body["reasoning_effort"] = self.reasoning_effort
            body["include_reasoning"] = False  # only the answer is shown and stored
        if json_schema is not None:
            if json_mode == "strict":
                body["response_format"] = {
                    "type": "json_schema",
                    "json_schema": {"name": "lifeos_response", "strict": True, "schema": strict_schema(json_schema)},
                }
            else:
                body["response_format"] = {"type": "json_object"}
        if tools:
            body["tools"] = [
                {
                    "type": "function",
                    "function": {"name": t.name, "description": t.description, "parameters": t.parameters},
                }
                for t in tools
            ]
            body["tool_choice"] = tool_choice
            body["parallel_tool_calls"] = False  # gpt-oss models don't support parallel tool use
        if stream:
            body["stream_options"] = {"include_usage": True}
        return body

    # -- response parsing ---------------------------------------------------
    @staticmethod
    def _usage(data: dict[str, Any]) -> dict[str, Any]:
        usage = data.get("usage") or (data.get("x_groq") or {}).get("usage") or {}
        return usage if isinstance(usage, dict) else {}

    def _parse(self, data: dict[str, Any]) -> AIResult:
        choice = (data.get("choices") or [{}])[0]
        msg = choice.get("message") or {}
        usage = self._usage(data)
        calls = [
            ToolCall(
                id=str(c.get("id") or ""),
                name=str((c.get("function") or {}).get("name") or ""),
                arguments=str((c.get("function") or {}).get("arguments") or "{}"),
            )
            for c in msg.get("tool_calls") or []
        ]
        return AIResult(
            text=msg.get("content") or "",
            model=data.get("model") or self.model,
            input_tokens=usage.get("prompt_tokens"),
            output_tokens=usage.get("completion_tokens"),
            finish_reason=choice.get("finish_reason"),
            tool_calls=calls,
            raw=data,
        )

    @staticmethod
    def _empty_error(finish_reason: str | None) -> AIProviderError:
        if finish_reason == "length":
            return AIProviderError("The AI response was cut off before it produced an answer. Please try again.")
        return AIProviderError("The AI provider returned an empty response. Please try again.")

    def _log_usage(self, result: AIResult, kind: str) -> None:
        # Counts only; prompts and replies are never logged.
        log.info(
            "ai_usage",
            provider=self.name,
            model=result.model,
            kind=kind,
            input_tokens=result.input_tokens,
            output_tokens=result.output_tokens,
            tool_calls=len(result.tool_calls),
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
        tools: list[ToolSpec] | None = None,
        tool_choice: ToolChoice = "auto",
    ) -> AIResult:
        json_mode = "strict" if self.model in STRICT_JSON_MODELS else "object"
        body = self._body(
            messages,
            system=system,
            temperature=temperature,
            max_output_tokens=max_output_tokens,
            json_schema=json_schema,
            json_mode=json_mode,
            tools=tools,
            tool_choice=tool_choice,
        )
        try:
            result = self._parse(self._request("POST", "/chat/completions", body))
        except AIProviderError as exc:
            # A schema Groq can't compile in strict mode: retry once in JSON Object Mode.
            if json_schema is None or json_mode != "strict" or "rejected the request" not in exc.message:
                raise
            log.info("ai_strict_schema_fallback", model=self.model)
            body = self._body(
                messages,
                system=system,
                temperature=temperature,
                max_output_tokens=max_output_tokens,
                json_schema=json_schema,
                json_mode="object",
            )
            result = self._parse(self._request("POST", "/chat/completions", body))
        if json_schema is not None and result.text.strip():
            with contextlib.suppress(ValueError):  # callers report unparseable JSON to the user
                result.text = json.dumps(drop_nulls(json.loads(result.text)))
        if not result.text.strip() and not result.tool_calls:
            raise self._empty_error(result.finish_reason)
        self._log_usage(result, "generate")
        return result

    def stream(
        self,
        messages: list[ChatMessage],
        *,
        system: str | None = None,
        temperature: float = 0.4,
        max_output_tokens: int = 2048,
        tools: list[ToolSpec] | None = None,
        tool_choice: ToolChoice = "auto",
    ) -> Iterator[str | AIResult]:
        """Yields text deltas, then one final AIResult (full text, usage and any tool calls)."""
        s = get_settings()
        headers = self._headers()
        body = self._body(
            messages,
            system=system,
            temperature=temperature,
            max_output_tokens=max_output_tokens,
            tools=tools,
            tool_choice=tool_choice,
            stream=True,
        )
        text_parts: list[str] = []
        calls: dict[int, dict[str, str]] = {}
        usage: dict[str, Any] = {}
        model = self.model
        finish: str | None = None
        try:
            with httpx.Client(timeout=s.ai_timeout_seconds) as client:
                for attempt in range(s.ai_max_retries + 1):
                    with client.stream("POST", f"{self.base_url}/chat/completions", headers=headers, json=body) as resp:
                        if resp.status_code != 200:
                            resp.read()
                            err = self._error_for(resp)
                            wait = self._backoff(attempt, resp) if resp.status_code in RETRYABLE else None
                            if wait is None or attempt >= s.ai_max_retries:
                                raise err
                            time.sleep(wait)
                            continue  # nothing was yielded yet, so retrying is safe
                        for line in resp.iter_lines():
                            if not line.startswith("data:"):
                                continue
                            payload = line[5:].strip()
                            if payload == "[DONE]":
                                break
                            try:
                                data = json.loads(payload)
                            except ValueError:
                                continue
                            if isinstance(data.get("error"), dict):
                                msg = str(data["error"].get("message") or "").strip().rstrip(".")
                                raise AIProviderError(
                                    f"The AI provider stopped the response{': ' + msg[:200] if msg else ''}."
                                )
                            model = data.get("model") or model
                            usage = self._usage(data) or usage
                            for choice in data.get("choices") or []:
                                delta = choice.get("delta") or {}
                                piece = delta.get("content")
                                if piece:
                                    text_parts.append(piece)
                                    yield piece
                                for tc in delta.get("tool_calls") or []:
                                    slot = calls.setdefault(int(tc.get("index", 0)), {"id": "", "name": "", "args": ""})
                                    fn = tc.get("function") or {}
                                    slot["id"] = tc.get("id") or slot["id"]
                                    slot["name"] += fn.get("name") or ""
                                    slot["args"] += fn.get("arguments") or ""
                                finish = choice.get("finish_reason") or finish
                        break
        except httpx.TimeoutException as exc:
            raise AITimeoutError("The AI provider took too long to respond. Please try again.") from exc
        except httpx.HTTPError as exc:
            raise AIProviderError(f"Couldn't reach the AI provider ({type(exc).__name__}).") from exc
        final = AIResult(
            text="".join(text_parts),
            model=model,
            input_tokens=usage.get("prompt_tokens"),
            output_tokens=usage.get("completion_tokens"),
            finish_reason=finish,
            tool_calls=[
                ToolCall(id=c["id"], name=c["name"], arguments=c["args"] or "{}")
                for _, c in sorted(calls.items())
                if c["name"]
            ],
        )
        if not final.text.strip() and not final.tool_calls:
            raise self._empty_error(finish)
        self._log_usage(final, "stream")
        yield final

    def embed(self, texts: list[str], task: EmbedTask = "document") -> list[list[float]]:
        raise AINotConfiguredError("Groq doesn't provide embeddings. Set EMBEDDING_PROVIDER to enable semantic search.")

    def list_models(self) -> list[str]:
        """IDs of the models this API key can use (GET /models). Used by verification, not per request."""
        data = self._request("GET", "/models")
        return sorted(str(m.get("id")) for m in data.get("data", []) if isinstance(m, dict) and m.get("id"))
