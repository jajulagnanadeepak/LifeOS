"""LIVE Groq integration test: real HTTPS calls to api.groq.com that use real API quota.

Skipped unless a key is supplied, so the default suite stays deterministic and offline:
    GROQ_API_KEY=gsk_... pytest tests/test_groq_live.py -v
(conftest moves GROQ_API_KEY to LIFEOS_LIVE_GROQ_API_KEY so the rest of the app never sees it.)
Optionally set GROQ_LIVE_MODEL to verify a model other than the default.
"""

import json
import os

import pytest

from app.services.ai.groq import GroqProvider
from app.services.ai.provider import AIProviderError, AIResult, ChatMessage, ToolSpec

KEY = os.environ.get("LIFEOS_LIVE_GROQ_API_KEY", "")
MODEL = os.environ.get("GROQ_LIVE_MODEL", "openai/gpt-oss-120b")

pytestmark = pytest.mark.skipif(not KEY, reason="live Groq test: set GROQ_API_KEY to run")


@pytest.fixture
def groq() -> GroqProvider:
    return GroqProvider(KEY, MODEL)


def test_live_model_is_available(groq: GroqProvider) -> None:
    assert MODEL in groq.list_models()


def test_live_chat_with_history(groq: GroqProvider) -> None:
    msgs = [
        ChatMessage("user", "My favourite colour is teal. Reply only OK."),
        ChatMessage("assistant", "OK"),
        ChatMessage("user", "What is my favourite colour? Answer with one word."),
    ]
    result = groq.generate(msgs, system="You are terse.", temperature=0)
    assert "teal" in result.text.lower()
    assert result.input_tokens and result.output_tokens


def test_live_streaming(groq: GroqProvider) -> None:
    out = list(groq.stream([ChatMessage("user", "Count from 1 to 5, separated by spaces.")], temperature=0))
    final = out[-1]
    assert isinstance(final, AIResult) and "1" in final.text and "5" in final.text
    assert all(isinstance(p, str) for p in out[:-1]) and len(out) >= 2


def test_live_structured_json(groq: GroqProvider) -> None:
    schema = {
        "type": "object",
        "properties": {
            "kind": {"type": "string", "enum": ["task", "note"]},
            "title": {"type": "string"},
            "due_date": {"type": "string"},
        },
        "required": ["kind", "title"],
    }
    result = groq.generate(
        [ChatMessage("user", "Buy milk tomorrow (today is 2027-01-04).")],
        system="Classify the user's text as a LifeOS record.",
        json_schema=schema,
        temperature=0,
    )
    data = json.loads(result.text)
    assert data["kind"] == "task" and "milk" in data["title"].lower()


def test_live_tool_calling(groq: GroqProvider) -> None:
    tool = ToolSpec(
        "list_tasks",
        "List the user's tasks",
        {"type": "object", "properties": {"status": {"type": "string", "enum": ["open", "completed", "all"]}}},
    )
    first = groq.generate([ChatMessage("user", "What are my open tasks?")], tools=[tool], tool_choice="required")
    assert first.tool_calls and first.tool_calls[0].name == "list_tasks"
    msgs = [
        ChatMessage("user", "What are my open tasks?"),
        ChatMessage("assistant", first.text, tool_calls=tuple(first.tool_calls)),
        ChatMessage(
            "tool", '{"tasks": [{"title": "File taxes"}]}', tool_call_id=first.tool_calls[0].id, name="list_tasks"
        ),
    ]
    final = groq.generate(msgs, tools=[tool], tool_choice="none")
    assert "tax" in final.text.lower()


def test_live_invalid_key_is_rejected() -> None:
    with pytest.raises(AIProviderError, match="GROQ_API_KEY"):
        GroqProvider("gsk_" + "x" * 48, MODEL).generate([ChatMessage("user", "ping")])
