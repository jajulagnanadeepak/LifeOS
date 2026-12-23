"""The real GroqProvider HTTP code, exercised against a local server that speaks Groq's
OpenAI-compatible REST shapes (POST /chat/completions with and without SSE streaming, GET /models).

MOCKED: these tests make no network call and use no API key. They verify request construction,
response/SSE parsing, structured outputs, tool calling, retries, error mapping and usage, plus the
assistant's tool loop end to end through the API. A real call with a real key is in
tests/test_groq_live.py (opt-in) and scripts/verify_groq.py (manual).
"""

import json
import threading
from collections.abc import Callable, Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.services.ai.groq import GroqProvider, drop_nulls, strict_schema
from app.services.ai.provider import (
    AINotConfiguredError,
    AIProviderError,
    AIRateLimitError,
    AIResult,
    AITimeoutError,
    ChatMessage,
    NullProvider,
    ToolCall,
    ToolSpec,
    get_ai_provider,
    get_embedding_provider,
    set_ai_provider,
)
from tests.conftest import auth_header, register, two_users

Responder = Callable[[str, dict[str, Any] | None, dict[str, str]], tuple[int, dict[str, str], bytes]]
SECRET = "gsk_test_secret_value_never_logged"


class FakeGroq:
    def __init__(self) -> None:
        self.requests: list[dict[str, Any]] = []
        self.responders: list[Responder] = []
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def _handle(self) -> None:
                length = int(self.headers.get("Content-Length") or 0)
                body = json.loads(self.rfile.read(length)) if length else None
                headers = {k.lower(): v for k, v in self.headers.items()}
                fake.requests.append({"method": self.command, "path": self.path, "body": body, "headers": headers})
                responder = fake.responders.pop(0) if fake.responders else completion("default")
                status_, extra, payload = responder(self.path, body, headers)
                self.send_response(status_)
                for k, v in extra.items():
                    self.send_header(k, v)
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            do_POST = _handle  # noqa: N815
            do_GET = _handle  # noqa: N815

            def log_message(self, *args: Any) -> None:
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}/openai/v1"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def provider(self, key: str | None = SECRET, model: str = "openai/gpt-oss-120b") -> GroqProvider:
        return GroqProvider(key, model, base_url=self.url, reasoning_effort="low")


def _json(status_: int, data: dict[str, Any], extra: dict[str, str] | None = None) -> tuple[int, dict[str, str], bytes]:
    return status_, {"Content-Type": "application/json", **(extra or {})}, json.dumps(data).encode()


def completion(
    text: str | None, *, tool_calls: list[dict[str, Any]] | None = None, finish: str = "stop", usage: bool = True
) -> Responder:
    def r(path: str, body: dict[str, Any] | None, headers: dict[str, str]) -> tuple[int, dict[str, str], bytes]:
        msg: dict[str, Any] = {"role": "assistant", "content": text}
        if tool_calls:
            msg["tool_calls"] = tool_calls
        data: dict[str, Any] = {
            "id": "chatcmpl-1",
            "object": "chat.completion",
            "model": "openai/gpt-oss-120b",
            "choices": [{"index": 0, "message": msg, "finish_reason": "tool_calls" if tool_calls else finish}],
            "x_groq": {"id": "req_1"},
        }
        if usage:
            data["usage"] = {"prompt_tokens": 21, "completion_tokens": 9, "total_tokens": 30}
        return _json(200, data)

    return r


def sse(chunks: list[dict[str, Any] | str]) -> Responder:
    def r(path: str, body: dict[str, Any] | None, headers: dict[str, str]) -> tuple[int, dict[str, str], bytes]:
        lines = [f"data: {c if isinstance(c, str) else json.dumps(c)}\n\n" for c in chunks]
        return 200, {"Content-Type": "text/event-stream"}, "".join(lines).encode()

    return r


def delta(
    content: str | None = None, tool_calls: list[dict[str, Any]] | None = None, finish: str | None = None
) -> dict[str, Any]:
    d: dict[str, Any] = {}
    if content is not None:
        d["content"] = content
    if tool_calls is not None:
        d["tool_calls"] = tool_calls
    return {"model": "openai/gpt-oss-120b", "choices": [{"index": 0, "delta": d, "finish_reason": finish}]}


def error(code: int, message: str = "", retry_after: str | None = None) -> Responder:
    def r(path: str, body: dict[str, Any] | None, headers: dict[str, str]) -> tuple[int, dict[str, str], bytes]:
        extra = {"retry-after": retry_after} if retry_after else {}
        return _json(code, {"error": {"message": message, "type": "invalid_request_error"}}, extra)

    return r


@pytest.fixture
def groq() -> Iterator[FakeGroq]:
    fake = FakeGroq()
    s = get_settings()
    old = s.ai_max_retries, s.ai_timeout_seconds
    s.ai_max_retries = 2
    yield fake
    s.ai_max_retries, s.ai_timeout_seconds = old
    fake.server.shutdown()


# ------------------------------------------------------------------ configuration
def test_groq_is_the_default_provider_and_needs_no_gemini_key() -> None:
    s = get_settings()
    assert s.ai_provider == "groq" and s.groq_model == "openai/gpt-oss-120b"
    p = get_ai_provider()
    assert isinstance(p, GroqProvider) and p.is_configured() is False  # no key in tests
    # Groq can't embed; with EMBEDDING_PROVIDER=auto semantic search is off, not broken.
    assert isinstance(get_embedding_provider(), NullProvider)
    with pytest.raises(AINotConfiguredError):
        p.generate([ChatMessage("user", "hi")])


def test_not_configured_makes_no_request(groq: FakeGroq) -> None:
    with pytest.raises(AINotConfiguredError, match="GROQ_API_KEY"):
        groq.provider(key=None).generate([ChatMessage("user", "hi")])
    with pytest.raises(AINotConfiguredError):
        list(groq.provider(key=None).stream([ChatMessage("user", "hi")]))
    assert groq.requests == []


def test_embed_is_unsupported(groq: FakeGroq) -> None:
    p = groq.provider()
    assert p.supports_embeddings is False and p.supports_tools is True
    with pytest.raises(AINotConfiguredError, match="embeddings"):
        p.embed(["x"])
    assert groq.requests == []


# ------------------------------------------------------------------ chat completion
def test_generate_builds_openai_compatible_request_with_history(groq: FakeGroq) -> None:
    groq.responders = [completion("Hello Ada")]
    history = [ChatMessage("user", "Hi"), ChatMessage("assistant", "Hello!"), ChatMessage("user", "My name?")]
    result = groq.provider().generate(history, system="Be brief.", temperature=0.2, max_output_tokens=300)
    assert result.text == "Hello Ada" and result.model == "openai/gpt-oss-120b"
    assert (result.input_tokens, result.output_tokens, result.finish_reason) == (21, 9, "stop")
    req = groq.requests[0]
    assert req["path"] == "/openai/v1/chat/completions" and req["method"] == "POST"
    assert req["headers"]["authorization"] == f"Bearer {SECRET}"
    body = req["body"]
    assert body["model"] == "openai/gpt-oss-120b" and body["stream"] is False and body["temperature"] == 0.2
    assert body["messages"] == [
        {"role": "system", "content": "Be brief."},
        {"role": "user", "content": "Hi"},
        {"role": "assistant", "content": "Hello!"},
        {"role": "user", "content": "My name?"},
    ]
    # Reasoning model: effort set, reasoning text not returned, headroom for reasoning tokens.
    assert body["reasoning_effort"] == "low" and body["include_reasoning"] is False
    assert body["max_completion_tokens"] == 300 + 1024
    assert "tools" not in body and "response_format" not in body


def test_non_reasoning_model_gets_no_reasoning_params(groq: FakeGroq) -> None:
    groq.responders = [completion("ok")]
    groq.provider(model="llama-3.3-70b-versatile").generate([ChatMessage("user", "x")], max_output_tokens=100)
    body = groq.requests[0]["body"]
    assert "reasoning_effort" not in body and "include_reasoning" not in body
    assert body["max_completion_tokens"] == 100


def test_empty_and_truncated_answers_are_errors_not_blank_replies(groq: FakeGroq) -> None:
    groq.responders = [completion("", finish="length")]
    with pytest.raises(AIProviderError, match="cut off"):
        groq.provider().generate([ChatMessage("user", "x")])
    groq.responders = [completion(None)]
    with pytest.raises(AIProviderError, match="empty"):
        groq.provider().generate([ChatMessage("user", "x")])


# ------------------------------------------------------------------ structured JSON
SCHEMA = {
    "type": "object",
    "properties": {
        "kind": {"type": "string", "enum": ["task", "note"]},
        "title": {"type": "string"},
        "priority": {"type": "string", "enum": ["low", "high"]},
        "meta": {"type": "object", "properties": {"n": {"type": "integer"}}},
        "items": {"type": "array", "items": {"type": "object", "properties": {"a": {"type": "string"}}}},
    },
    "required": ["kind", "title"],
}


def test_strict_schema_conversion() -> None:
    s = strict_schema(SCHEMA)
    assert s["additionalProperties"] is False
    assert s["required"] == ["kind", "title", "priority", "meta", "items"]
    assert s["properties"]["kind"] == {"type": "string", "enum": ["task", "note"]}  # was required: unchanged
    assert s["properties"]["priority"] == {"type": ["string", "null"], "enum": ["low", "high", None]}
    assert s["properties"]["meta"]["type"] == ["object", "null"]
    assert s["properties"]["meta"]["additionalProperties"] is False and s["properties"]["meta"]["required"] == ["n"]
    assert s["properties"]["items"]["items"]["required"] == ["a"]
    assert SCHEMA["required"] == ["kind", "title"]  # input not mutated
    assert drop_nulls({"a": None, "b": {"c": None, "d": 1}, "e": [{"f": None}]}) == {"b": {"d": 1}, "e": [{}]}


def test_generate_strict_json_schema(groq: FakeGroq) -> None:
    groq.responders = [
        completion(json.dumps({"kind": "task", "title": "Buy milk", "priority": None, "meta": None, "items": []}))
    ]
    result = groq.provider().generate([ChatMessage("user", "buy milk")], json_schema=SCHEMA)
    assert json.loads(result.text) == {"kind": "task", "title": "Buy milk", "items": []}  # nulls removed
    rf = groq.requests[0]["body"]["response_format"]
    assert rf["type"] == "json_schema" and rf["json_schema"]["strict"] is True
    assert rf["json_schema"]["schema"]["additionalProperties"] is False


def test_json_object_mode_for_models_without_strict_support(groq: FakeGroq) -> None:
    groq.responders = [completion('{"kind": "note", "title": "x"}')]
    groq.provider(model="llama-3.3-70b-versatile").generate([ChatMessage("user", "x")], system="S", json_schema=SCHEMA)
    body = groq.requests[0]["body"]
    assert body["response_format"] == {"type": "json_object"}
    assert "JSON Schema" in body["messages"][0]["content"] and body["messages"][0]["content"].startswith("S")


def test_strict_schema_rejection_falls_back_to_json_object_once(groq: FakeGroq) -> None:
    groq.responders = [
        error(400, "invalid JSON schema for response_format"),
        completion('{"kind": "task", "title": "t"}'),
    ]
    result = groq.provider().generate([ChatMessage("user", "x")], json_schema=SCHEMA)
    assert json.loads(result.text)["title"] == "t"
    assert [r["body"]["response_format"]["type"] for r in groq.requests] == ["json_schema", "json_object"]


# ------------------------------------------------------------------ tool calling
TOOL = ToolSpec("list_tasks", "List tasks", {"type": "object", "properties": {"status": {"type": "string"}}})


def test_tool_calls_request_and_response(groq: FakeGroq) -> None:
    call = {"id": "call_1", "type": "function", "function": {"name": "list_tasks", "arguments": '{"status":"open"}'}}
    groq.responders = [completion(None, tool_calls=[call]), completion("You have 2 tasks.")]
    p = groq.provider()
    first = p.generate([ChatMessage("user", "tasks?")], tools=[TOOL])
    assert first.tool_calls == [ToolCall("call_1", "list_tasks", '{"status":"open"}')] and first.text == ""
    body = groq.requests[0]["body"]
    assert body["tools"][0] == {
        "type": "function",
        "function": {"name": "list_tasks", "description": "List tasks", "parameters": TOOL.parameters},
    }
    assert body["tool_choice"] == "auto" and body["parallel_tool_calls"] is False
    msgs = [
        ChatMessage("user", "tasks?"),
        ChatMessage("assistant", "", tool_calls=tuple(first.tool_calls)),
        ChatMessage("tool", '{"count": 2}', tool_call_id="call_1", name="list_tasks"),
    ]
    assert p.generate(msgs, tools=[TOOL], tool_choice="none").text == "You have 2 tasks."
    sent = groq.requests[1]["body"]["messages"]
    assert sent[1] == {"role": "assistant", "content": None, "tool_calls": [call]}
    assert sent[2] == {"role": "tool", "tool_call_id": "call_1", "name": "list_tasks", "content": '{"count": 2}'}
    assert groq.requests[1]["body"]["tool_choice"] == "none"


# ------------------------------------------------------------------ streaming
def test_stream_yields_deltas_then_final_result_with_usage(groq: FakeGroq) -> None:
    groq.responders = [
        sse(
            [
                delta("Hel"),
                delta("lo"),
                delta(None, finish="stop"),
                {"choices": [], "usage": {"prompt_tokens": 5, "completion_tokens": 2}},
                "[DONE]",
            ]
        )
    ]
    out = list(groq.provider().stream([ChatMessage("user", "hi")], system="S"))
    assert out[:2] == ["Hel", "lo"]
    final = out[-1]
    assert isinstance(final, AIResult) and final.text == "Hello"
    assert (final.input_tokens, final.output_tokens, final.finish_reason) == (5, 2, "stop")
    body = groq.requests[0]["body"]
    assert body["stream"] is True and body["stream_options"] == {"include_usage": True}


def test_stream_reads_usage_from_x_groq(groq: FakeGroq) -> None:
    last = delta(None, finish="stop")
    last["x_groq"] = {"id": "req_1", "usage": {"prompt_tokens": 8, "completion_tokens": 3}}
    groq.responders = [sse([delta("Hi"), last, "[DONE]"])]
    final = list(groq.provider().stream([ChatMessage("user", "hi")]))[-1]
    assert isinstance(final, AIResult) and (final.input_tokens, final.output_tokens) == (8, 3)


def test_stream_accumulates_tool_call_fragments(groq: FakeGroq) -> None:
    groq.responders = [
        sse(
            [
                delta(tool_calls=[{"index": 0, "id": "call_9", "function": {"name": "list_", "arguments": '{"sta'}}]),
                delta(tool_calls=[{"index": 0, "function": {"name": "tasks", "arguments": 'tus":"all"}'}}]),
                delta(None, finish="tool_calls"),
                "[DONE]",
            ]
        )
    ]
    out = list(groq.provider().stream([ChatMessage("user", "x")], tools=[TOOL]))
    assert len(out) == 1  # no text deltas, only the final result
    final = out[0]
    assert isinstance(final, AIResult)
    assert final.tool_calls == [ToolCall("call_9", "list_tasks", '{"status":"all"}')]
    assert final.finish_reason == "tool_calls"


def test_stream_error_event_and_http_error(groq: FakeGroq) -> None:
    groq.responders = [sse([delta("par"), {"error": {"message": "Internal failure."}}])]
    with pytest.raises(AIProviderError, match="stopped the response: Internal failure"):
        list(groq.provider().stream([ChatMessage("user", "x")]))
    groq.responders = [error(401, "Invalid API Key")]
    with pytest.raises(AIProviderError, match="GROQ_API_KEY"):
        list(groq.provider().stream([ChatMessage("user", "x")]))


def test_stream_retries_before_any_output(groq: FakeGroq) -> None:
    groq.responders = [error(503), sse([delta("ok"), "[DONE]"])]
    out = list(groq.provider().stream([ChatMessage("user", "x")]))
    assert out[0] == "ok" and len(groq.requests) == 2


# ------------------------------------------------------------------ errors, retries, rate limits
def test_transient_errors_are_retried(groq: FakeGroq) -> None:
    groq.responders = [error(500), error(503), completion("third time")]
    assert groq.provider().generate([ChatMessage("user", "x")]).text == "third time"
    assert len(groq.requests) == 3


def test_rate_limit_short_retry_after_is_honoured(groq: FakeGroq) -> None:
    groq.responders = [error(429, "Rate limit reached", retry_after="0"), completion("ok")]
    assert groq.provider().generate([ChatMessage("user", "x")]).text == "ok"
    assert len(groq.requests) == 2


def test_rate_limit_long_retry_after_fails_fast(groq: FakeGroq) -> None:
    groq.responders = [error(429, "Rate limit reached", retry_after="30")]
    with pytest.raises(AIRateLimitError, match="Try again in 31 seconds"):
        groq.provider().generate([ChatMessage("user", "x")])
    assert len(groq.requests) == 1


def test_capacity_exceeded_498_maps_to_rate_limit(groq: FakeGroq) -> None:
    get_settings().ai_max_retries = 0
    groq.responders = [error(498, "Flex tier capacity exceeded")]
    with pytest.raises(AIRateLimitError, match="capacity"):
        groq.provider().generate([ChatMessage("user", "x")])


@pytest.mark.parametrize(
    ("code", "message", "expected"),
    [
        (401, "Invalid API Key", "GROQ_API_KEY"),
        (403, "Forbidden", "GROQ_API_KEY"),
        (404, "The model `nope` does not exist", "isn't available"),
        (413, "Request too large", "too large"),
        (400, "messages: must not be empty", "rejected the request: messages: must not be empty"),
    ],
)
def test_client_errors_map_to_clear_messages_without_retry(
    groq: FakeGroq, code: int, message: str, expected: str
) -> None:
    groq.responders = [error(code, message)]
    with pytest.raises(AIProviderError) as info:
        groq.provider().generate([ChatMessage("user", "x")])
    assert expected in info.value.message and SECRET not in info.value.message
    assert len(groq.requests) == 1


def test_timeout_maps_to_ai_timeout() -> None:
    s = get_settings()
    old = s.ai_max_retries, s.ai_timeout_seconds
    s.ai_max_retries, s.ai_timeout_seconds = 0, 0.3
    server = ThreadingHTTPServer(
        ("127.0.0.1", 0),
        type(
            "Slow",
            (BaseHTTPRequestHandler,),
            {
                "do_POST": lambda self: __import__("time").sleep(2),
                "log_message": lambda self, *a: None,
            },
        ),
    )
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        p = GroqProvider(SECRET, "openai/gpt-oss-120b", base_url=f"http://127.0.0.1:{server.server_address[1]}")
        with pytest.raises(AITimeoutError):
            p.generate([ChatMessage("user", "x")])
    finally:
        s.ai_max_retries, s.ai_timeout_seconds = old
        server.shutdown()


def test_list_models(groq: FakeGroq) -> None:
    groq.responders = [
        lambda p, b, h: _json(
            200, {"object": "list", "data": [{"id": "openai/gpt-oss-120b"}, {"id": "llama-3.1-8b-instant"}]}
        )
    ]
    assert groq.provider().list_models() == ["llama-3.1-8b-instant", "openai/gpt-oss-120b"]
    assert groq.requests[0]["method"] == "GET" and groq.requests[0]["path"] == "/openai/v1/models"


# ------------------------------------------------------------------ assistant tool loop, through the API
def _tool_call(name: str, args: dict[str, Any], cid: str = "call_1") -> dict[str, Any]:
    return {"id": cid, "type": "function", "function": {"name": name, "arguments": json.dumps(args)}}


def test_assistant_streams_with_read_only_tools_scoped_to_the_user(client: TestClient, groq: FakeGroq) -> None:
    a, b = two_users(client)
    client.post("/api/v1/tasks", headers=a, json={"title": "Ada's report", "due_date": "2027-01-04"})
    client.post("/api/v1/tasks", headers=b, json={"title": "Bob's secret plan"})
    client.patch("/api/v1/users/me/settings", headers=a, json={"privacy_ai_use_personal_data": True})
    set_ai_provider(groq.provider())
    groq.responders = [
        sse(
            [
                delta(tool_calls=[{"index": 0, **_tool_call("list_tasks", {"status": "all"})}]),
                delta(None, finish="tool_calls"),
                {"choices": [], "usage": {"prompt_tokens": 100, "completion_tokens": 10}},
                "[DONE]",
            ]
        ),
        sse(
            [
                delta("You have one task: "),
                delta("Ada's report."),
                delta(None, finish="stop"),
                {"choices": [], "usage": {"prompt_tokens": 150, "completion_tokens": 12}},
                "[DONE]",
            ]
        ),
    ]
    conv = client.post("/api/v1/ai/conversations", headers=a, json={"mode": "personal"}).json()
    with client.stream(
        "POST",
        f"/api/v1/ai/conversations/{conv['id']}/messages",
        headers=a,
        json={"content": "My tasks?", "stream": True},
    ) as r:
        events = [json.loads(line[5:]) for line in r.iter_lines() if line.startswith("data:")]
    assert [e["type"] for e in events] == ["delta", "delta", "done"]
    done = events[-1]["message"]
    assert done["content"] == "You have one task: Ada's report."
    assert done["input_tokens"] == 250 and done["output_tokens"] == 22  # summed across both rounds
    first, second = (r["body"] for r in groq.requests)
    assert {t["function"]["name"] for t in first["tools"]} >= {"list_tasks", "search_notes_and_documents"}
    assert "Tools:" in first["messages"][0]["content"]
    tool_msg = second["messages"][-1]
    assert tool_msg["role"] == "tool" and tool_msg["tool_call_id"] == "call_1"
    assert "Ada's report" in tool_msg["content"] and "Bob's secret plan" not in tool_msg["content"]
    assert tool_msg["content"].startswith("<data>")
    # Nothing was created by the lookups.
    assert len(client.get("/api/v1/tasks", headers=a).json()["items"]) == 1


def test_assistant_non_streaming_tool_loop_and_bad_arguments(client: TestClient, groq: FakeGroq) -> None:
    h = auth_header(register(client)["access_token"])
    client.patch("/api/v1/users/me/settings", headers=h, json={"privacy_ai_use_personal_data": True})
    set_ai_provider(groq.provider())
    groq.responders = [
        completion(None, tool_calls=[_tool_call("list_calendar_events", {"start_date": "bad", "end_date": "x"})]),
        completion(None, tool_calls=[_tool_call("delete_everything", {}, "call_2")]),
        completion("I couldn't look that up."),
    ]
    conv = client.post("/api/v1/ai/conversations", headers=h, json={"mode": "personal"}).json()
    msg = client.post(f"/api/v1/ai/conversations/{conv['id']}/messages", headers=h, json={"content": "Events?"}).json()
    assert msg["content"] == "I couldn't look that up."
    assert "YYYY-MM-DD" in groq.requests[1]["body"]["messages"][-1]["content"]
    assert "Unknown tool" in groq.requests[2]["body"]["messages"][-1]["content"]


def test_tool_rounds_are_capped(client: TestClient, groq: FakeGroq) -> None:
    from app.services.ai.tools import MAX_TOOL_ROUNDS

    h = auth_header(register(client)["access_token"])
    client.patch("/api/v1/users/me/settings", headers=h, json={"privacy_ai_use_personal_data": True})
    set_ai_provider(groq.provider())
    groq.responders = [
        completion(None, tool_calls=[_tool_call("learning_overview", {})]) for _ in range(MAX_TOOL_ROUNDS)
    ]
    groq.responders.append(completion("Done."))
    conv = client.post("/api/v1/ai/conversations", headers=h, json={"mode": "personal"}).json()
    msg = client.post(
        f"/api/v1/ai/conversations/{conv['id']}/messages", headers=h, json={"content": "Learning?"}
    ).json()
    assert msg["content"] == "Done." and len(groq.requests) == MAX_TOOL_ROUNDS + 1
    assert groq.requests[-1]["body"]["tool_choice"] == "none"


def test_general_mode_never_offers_tools(client: TestClient, groq: FakeGroq) -> None:
    h = auth_header(register(client)["access_token"])
    client.patch("/api/v1/users/me/settings", headers=h, json={"privacy_ai_use_personal_data": True})
    set_ai_provider(groq.provider())
    groq.responders = [completion("Hi!")]
    conv = client.post("/api/v1/ai/conversations", headers=h, json={}).json()
    client.post(f"/api/v1/ai/conversations/{conv['id']}/messages", headers=h, json={"content": "Hello"})
    assert "tools" not in groq.requests[0]["body"]


def test_tool_refuses_when_consent_withdrawn(client: TestClient) -> None:
    from app.services.ai.tools import ToolContext, run_tool

    data = register(client)
    import uuid

    ctx = ToolContext(user_id=uuid.UUID(data["user"]["id"]))
    out = run_tool(ctx, ToolCall("c", "list_tasks", "{}"))
    assert "isn't allowed" in out


def test_quick_capture_uses_strict_schema_through_the_api(client: TestClient, groq: FakeGroq) -> None:
    h = auth_header(register(client)["access_token"])
    set_ai_provider(groq.provider())
    groq.responders = [
        completion(
            json.dumps(
                {
                    "kind": "task",
                    "title": "Call mom",
                    "due_date": "2027-01-05",
                    "priority": None,
                    "details": None,
                    "explanation": "A to-do.",
                }
            )
        )
    ]
    r = client.post("/api/v1/ai/quick-capture", headers=h, json={"text": "call mom on tuesday"})
    assert r.status_code == 200, r.text
    assert r.json()["kind"] == "task" and r.json()["fields"] == {"title": "Call mom", "due_date": "2027-01-05"}
    assert groq.requests[0]["body"]["response_format"]["type"] == "json_schema"


def test_status_endpoints_report_groq_without_secrets(client: TestClient) -> None:
    s = get_settings()
    s.groq_api_key = SECRET
    try:
        h = auth_header(register(client)["access_token"])
        st = client.get("/api/v1/ai/status", headers=h).json()
        assert st["provider"] == "groq" and st["configured"] is True and st["model"] == "openai/gpt-oss-120b"
        assert st["tools"] is True and st["semantic_search"] is False
        for path in ("/api/v1/system/capabilities", "/api/v1/system/ai-status", "/api/v1/ai/status"):
            assert SECRET not in client.get(path, headers=h).text
    finally:
        s.groq_api_key = None


def test_groq_key_can_come_from_a_docker_secret_file(tmp_path: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    from app.core import config

    (tmp_path / "groq_api_key").write_text(f"  {SECRET}\n", encoding="utf-8")
    monkeypatch.setattr(config, "SECRETS_DIR", str(tmp_path))
    s = config.Settings(groq_api_key="")
    config._apply_secret_files(s)
    assert s.groq_api_key == SECRET
    # An explicit environment value wins over the file.
    s2 = config.Settings(groq_api_key="gsk_from_env")
    config._apply_secret_files(s2)
    assert s2.groq_api_key == "gsk_from_env"


def test_blank_api_keys_count_as_not_configured() -> None:
    from app.core.config import Settings

    s = Settings(groq_api_key="   ", gemini_api_key="")
    assert s.groq_api_key is None and s.gemini_api_key is None
    assert GroqProvider(s.groq_api_key, s.groq_model).is_configured() is False


def test_production_secrets_come_from_files(tmp_path: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """Prod compose passes the DB password, SECRET_KEY and API keys only as /run/secrets files."""
    from sqlalchemy.engine import make_url

    from app.core import config

    (tmp_path / "postgres_password").write_text("S3cure-db-pw/with:chars@\n", encoding="utf-8")
    (tmp_path / "secret_key").write_text("k" * 64, encoding="utf-8")
    (tmp_path / "smtp_password").write_text("smtp-pw", encoding="utf-8")
    monkeypatch.setattr(config, "SECRETS_DIR", str(tmp_path))
    s = config.Settings(database_url="postgresql+psycopg://lifeos@db:5432/lifeos", secret_key="", smtp_password="")
    config._apply_secret_files(s)
    url = make_url(s.database_url)
    assert (url.username, url.password, url.host, url.database) == (
        "lifeos",
        "S3cure-db-pw/with:chars@",
        "db",
        "lifeos",
    )
    assert s.secret_key == "k" * 64 and s.smtp_password == "smtp-pw"
    # A URL that already carries a password is left alone.
    s2 = config.Settings(database_url="postgresql+psycopg://lifeos:explicit@db:5432/lifeos")
    config._apply_secret_files(s2)
    assert make_url(s2.database_url).password == "explicit"
