"""The real GeminiProvider HTTP code, exercised against a local server that speaks Gemini's
REST shapes (generateContent, streamGenerateContent?alt=sse, batchEmbedContents).

This verifies request construction, SSE parsing, retries and error mapping without a network
call. A live call with a real key is covered by scripts/verify_gemini.py (manual)."""

import json
import threading
import time
from collections.abc import Callable, Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

import pytest

from app.core.config import get_settings
from app.services.ai.provider import (
    AIProviderError,
    AIRateLimitError,
    AIResult,
    AITimeoutError,
    ChatMessage,
    GeminiProvider,
)

Responder = Callable[[str, dict[str, Any], dict[str, str]], tuple[int, dict[str, str], bytes]]


class FakeGemini:
    def __init__(self) -> None:
        self.requests: list[dict[str, Any]] = []
        self.responders: list[Responder] = []
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self) -> None:  # noqa: N802
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                headers = {k.lower(): v for k, v in self.headers.items()}
                fake.requests.append({"path": self.path, "body": body, "headers": headers})
                responder = fake.responders.pop(0) if fake.responders else ok_text("default")
                status, extra, payload = responder(self.path, body, headers)
                self.send_response(status)
                for k, v in extra.items():
                    self.send_header(k, v)
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            def log_message(self, *args: Any) -> None:
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}/v1beta/models"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def provider(self, key: str | None = "test-key") -> GeminiProvider:
        p = GeminiProvider(key, "gemini-test", "embed-test")
        p._base = self.url  # type: ignore[misc]
        return p


def ok_text(text: str) -> Responder:
    def r(path: str, body: dict[str, Any], headers: dict[str, str]) -> tuple[int, dict[str, str], bytes]:
        data = {
            "candidates": [{"content": {"parts": [{"text": text}]}, "finishReason": "STOP"}],
            "usageMetadata": {"promptTokenCount": 12, "candidatesTokenCount": 5},
            "modelVersion": "gemini-test-001",
        }
        return 200, {"Content-Type": "application/json"}, json.dumps(data).encode()

    return r


def status(code: int, message: str = "", retry_after: str | None = None) -> Responder:
    def r(path: str, body: dict[str, Any], headers: dict[str, str]) -> tuple[int, dict[str, str], bytes]:
        extra = {"Content-Type": "application/json"}
        if retry_after:
            extra["Retry-After"] = retry_after
        return code, extra, json.dumps({"error": {"code": code, "message": message}}).encode()

    return r


def slow(seconds: float) -> Responder:
    def r(path: str, body: dict[str, Any], headers: dict[str, str]) -> tuple[int, dict[str, str], bytes]:
        time.sleep(seconds)
        return ok_text("late")(path, body, headers)

    return r


@pytest.fixture
def gemini() -> Iterator[FakeGemini]:
    fake = FakeGemini()
    s = get_settings()
    old = (s.ai_timeout_seconds, s.ai_max_retries)
    s.ai_timeout_seconds, s.ai_max_retries = 2.0, 2
    yield fake
    s.ai_timeout_seconds, s.ai_max_retries = old
    fake.server.shutdown()


def test_generate_builds_request_and_parses_usage(gemini: FakeGemini) -> None:
    gemini.responders.append(ok_text("Hello there"))
    r = gemini.provider().generate(
        [ChatMessage("user", "Hi"), ChatMessage("assistant", "Hey"), ChatMessage("user", "Again")],
        system="Be brief",
        json_schema={"type": "object"},
        temperature=0.2,
    )
    assert r.text == "Hello there" and r.input_tokens == 12 and r.output_tokens == 5 and r.model == "gemini-test-001"
    req = gemini.requests[0]
    assert req["path"].endswith("/gemini-test:generateContent")
    assert req["headers"]["x-goog-api-key"] == "test-key"  # key sent as a header, never in the URL
    assert "key=" not in req["path"]
    assert [c["role"] for c in req["body"]["contents"]] == ["user", "model", "user"]
    assert req["body"]["systemInstruction"]["parts"][0]["text"] == "Be brief"
    assert req["body"]["generationConfig"]["responseMimeType"] == "application/json"


def test_retries_rate_limits_then_succeeds(gemini: FakeGemini) -> None:
    gemini.responders += [status(429), status(503), ok_text("finally")]
    assert gemini.provider().generate([ChatMessage("user", "x")]).text == "finally"
    assert len(gemini.requests) == 3


def test_persistent_rate_limit_and_long_retry_after(gemini: FakeGemini) -> None:
    gemini.responders += [status(429)] * 3
    with pytest.raises(AIRateLimitError):
        gemini.provider().generate([ChatMessage("user", "x")])
    assert len(gemini.requests) == 3
    gemini.requests.clear()
    gemini.responders.append(status(429, retry_after="60"))
    with pytest.raises(AIRateLimitError):
        gemini.provider().generate([ChatMessage("user", "x")])
    assert len(gemini.requests) == 1  # doesn't sit waiting for a long Retry-After


def test_invalid_key_and_bad_request_are_not_retried(gemini: FakeGemini) -> None:
    gemini.responders.append(status(400, "API key not valid. Please pass a valid API key."))
    with pytest.raises(AIProviderError) as e:
        gemini.provider().generate([ChatMessage("user", "x")])
    assert "GEMINI_API_KEY" in e.value.message and len(gemini.requests) == 1
    gemini.responders.append(status(403, "Permission denied"))
    with pytest.raises(AIProviderError, match="rejected the API key"):
        gemini.provider().generate([ChatMessage("user", "x")])


def test_timeout(gemini: FakeGemini) -> None:
    get_settings().ai_timeout_seconds = 0.3
    get_settings().ai_max_retries = 0
    gemini.responders.append(slow(1.5))
    with pytest.raises(AITimeoutError):
        gemini.provider().generate([ChatMessage("user", "x")])


def test_safety_block_and_empty_answer(gemini: FakeGemini) -> None:
    gemini.responders.append(
        lambda p, b, h: (200, {}, json.dumps({"promptFeedback": {"blockReason": "SAFETY"}}).encode())
    )
    with pytest.raises(AIProviderError, match="safety"):
        gemini.provider().generate([ChatMessage("user", "x")])
    gemini.responders.append(ok_text("   "))
    with pytest.raises(AIProviderError, match="empty"):
        gemini.provider().generate([ChatMessage("user", "x")])


def test_streaming_parses_server_sent_events(gemini: FakeGemini) -> None:
    def sse(path: str, body: dict[str, Any], headers: dict[str, str]) -> tuple[int, dict[str, str], bytes]:
        chunks = ["Hel", "lo ", "world"]
        out = b""
        for i, c in enumerate(chunks):
            data: dict[str, Any] = {"candidates": [{"content": {"parts": [{"text": c}]}}]}
            if i == len(chunks) - 1:
                data["usageMetadata"] = {"promptTokenCount": 3, "candidatesTokenCount": 3}
            out += f"data: {json.dumps(data)}\r\n\r\n".encode()
        return 200, {"Content-Type": "text/event-stream"}, out

    gemini.responders.append(sse)
    pieces = list(gemini.provider().stream([ChatMessage("user", "hi")]))
    assert pieces[:3] == ["Hel", "lo ", "world"]
    final = pieces[-1]
    assert isinstance(final, AIResult) and final.text == "Hello world" and final.output_tokens == 3
    assert gemini.requests[0]["path"].endswith(":streamGenerateContent?alt=sse")


def test_stream_error_status(gemini: FakeGemini) -> None:
    gemini.responders.append(status(429))
    with pytest.raises(AIRateLimitError):
        list(gemini.provider().stream([ChatMessage("user", "hi")]))


def test_embeddings_request_and_validation(gemini: FakeGemini) -> None:
    def emb(path: str, body: dict[str, Any], headers: dict[str, str]) -> tuple[int, dict[str, str], bytes]:
        n = len(body["requests"])
        return 200, {}, json.dumps({"embeddings": [{"values": [0.1] * 768} for _ in range(n)]}).encode()

    gemini.responders.append(emb)
    vecs = gemini.provider().embed(["a", "b"], task="query")
    assert len(vecs) == 2 and len(vecs[0]) == 768
    req = gemini.requests[0]["body"]["requests"][0]
    assert (
        req["taskType"] == "RETRIEVAL_QUERY"
        and req["outputDimensionality"] == 768
        and req["model"] == "models/embed-test"
    )
    gemini.responders.append(lambda p, b, h: (200, {}, json.dumps({"embeddings": [{"values": [0.1] * 10}]}).encode()))
    with pytest.raises(AIProviderError, match="unexpected embeddings"):
        gemini.provider().embed(["a"])
