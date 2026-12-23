"""Live Groq verification (manual; uses real API quota). Nothing is simulated.

Direct provider checks (no LifeOS server needed), from backend/ with GROQ_API_KEY set in the shell:
    .venv/Scripts/python ../scripts/verify_groq.py --direct
End-to-end checks against a running LifeOS API whose process has GROQ_API_KEY set:
    .venv/Scripts/python ../scripts/verify_groq.py --base http://localhost:8002/api/v1

--direct checks: model availability (GET /models), chat, conversation history, streaming,
strict JSON output, tool calling, invalid-key error mapping.
--base registers a throwaway user (deleted at the end), then checks: status, chat, persistence,
streaming (SSE), consent gate, document RAG with citations, AI task proposals, that nothing is
created before confirmation, confirmation, quick capture, document assist and personal-mode
tool lookups. It prints real model output so a human can judge quality.
The key is never printed.
"""

import argparse
import json
import os
import sys
import time
import uuid

import httpx

results: list[tuple[str, bool, str]] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    results.append((name, ok, detail))
    print(f"[{'PASS' if ok else 'FAIL'}] {name}{' - ' + detail if detail else ''}")


def direct(model: str, key_file: str | None = None) -> int:
    sys.path.insert(0, ".")
    from app.services.ai.base import AIError, AIResult, ChatMessage, ToolSpec
    from app.services.ai.groq import GroqProvider

    key = os.environ.get("GROQ_API_KEY", "").strip()
    if not key and key_file:
        try:
            with open(key_file, encoding="utf-8") as fh:
                key = fh.read().strip()
        except OSError as exc:
            print(f"Can't read {key_file}: {exc.strerror}")
            return 2
    if not key:
        print("No Groq API key (GROQ_API_KEY or --key-file): live checks are BLOCKED.")
        return 2
    print(f"Using a Groq key of {len(key)} characters (not shown); model {model}")
    p = GroqProvider(key, model)

    def step(name: str, fn):  # type: ignore[no-untyped-def]
        t0 = time.perf_counter()
        try:
            ok, detail = fn()
        except AIError as e:
            ok, detail = False, f"{e.code}: {e.message}"
        check(name, ok, f"{detail} ({time.perf_counter() - t0:.1f}s)")

    def models():  # type: ignore[no-untyped-def]
        ids = p.list_models()
        return model in ids, f"{len(ids)} models; {model} {'present' if model in ids else 'MISSING'}"

    def chat():  # type: ignore[no-untyped-def]
        r = p.generate([ChatMessage("user", "Reply with exactly: pong")], temperature=0)
        return "pong" in r.text.lower(), f"{r.text[:60]!r} tokens {r.input_tokens}/{r.output_tokens} model={r.model}"

    def history():  # type: ignore[no-untyped-def]
        msgs = [ChatMessage("user", "My dog is called Biscuit. Say OK."), ChatMessage("assistant", "OK"),
                ChatMessage("user", "What is my dog's name? One word.")]
        r = p.generate(msgs, temperature=0)
        return "biscuit" in r.text.lower(), repr(r.text[:60])

    def stream():  # type: ignore[no-untyped-def]
        out = list(p.stream([ChatMessage("user", "Count from 1 to 10 separated by commas.")], temperature=0))
        final = out[-1]
        assert isinstance(final, AIResult)
        return len(out) >= 2 and "10" in final.text, f"{len(out) - 1} chunks, usage {final.input_tokens}/{final.output_tokens}"

    def structured():  # type: ignore[no-untyped-def]
        schema = {"type": "object", "properties": {"kind": {"type": "string", "enum": ["task", "note", "event"]},
                  "title": {"type": "string"}, "due_date": {"type": "string"}}, "required": ["kind", "title"]}
        r = p.generate([ChatMessage("user", "Dentist appointment on 2027-02-03 at 10am")], json_schema=schema,
                       system="Classify the text as one LifeOS record.", temperature=0)
        data = json.loads(r.text)
        return data.get("kind") in ("event", "task") and bool(data.get("title")), json.dumps(data)

    def tools():  # type: ignore[no-untyped-def]
        tool = ToolSpec("list_tasks", "List the user's tasks", {"type": "object", "properties": {
            "status": {"type": "string", "enum": ["open", "completed", "all"]}}})
        q = [ChatMessage("user", "What are my open tasks?")]
        first = p.generate(q, tools=[tool])
        if not first.tool_calls:
            return False, f"no tool call; text={first.text[:80]!r}"
        call = first.tool_calls[0]
        msgs = [*q, ChatMessage("assistant", first.text, tool_calls=tuple(first.tool_calls)),
                ChatMessage("tool", '{"tasks": [{"title": "Renew passport", "due_date": "2027-01-20"}]}',
                            tool_call_id=call.id, name=call.name)]
        final = p.generate(msgs, tools=[tool], tool_choice="none")
        return "passport" in final.text.lower(), f"called {call.name}({call.arguments}); answer {final.text[:80]!r}"

    def invalid():  # type: ignore[no-untyped-def]
        try:
            GroqProvider("gsk_" + "x" * 48, model).generate([ChatMessage("user", "ping")])
        except AIError as e:
            return e.code == "ai_provider_error" and "GROQ_API_KEY" in e.message, e.message
        return False, "unexpectedly succeeded"

    for name, fn in [("model available", models), ("chat completion", chat), ("conversation history", history),
                     ("streaming", stream), ("structured JSON (strict schema)", structured),
                     ("tool calling round trip", tools), ("invalid key rejected and mapped", invalid)]:
        step(name, fn)
    failed = [r for r in results if not r[1]]
    print(f"\n{len(results) - len(failed)}/{len(results)} checks passed")
    return 1 if failed else 0


def live(base: str) -> int:
    c = httpx.Client(base_url=base, timeout=120)
    email = f"groq-check-{uuid.uuid4().hex[:8]}@example.com"
    tok = c.post("/auth/register", json={"email": email, "password": "Secret123", "full_name": "Groq Check"}).json()["access_token"]
    c.headers["Authorization"] = f"Bearer {tok}"

    st = c.get("/ai/status").json()
    check("AI configured", st["configured"] is True, f"model={st['model']}")
    if not st["configured"]:
        return 1

    # 1. plain chat + persistence
    conv = c.post("/ai/conversations", json={}).json()
    t0 = time.perf_counter()
    r = c.post(f"/ai/conversations/{conv['id']}/messages", json={"content": "In one sentence, what is a Pomodoro timer?"})
    dt = time.perf_counter() - t0
    msg = r.json()
    check("general chat answered", r.status_code == 200 and len(msg.get("content", "")) > 20, f"{dt:.1f}s, tokens in/out {msg.get('input_tokens')}/{msg.get('output_tokens')}")
    print("   model said:", msg.get("content", "")[:300].replace("\n", " "))
    r2 = c.post(f"/ai/conversations/{conv['id']}/messages", json={"content": "Now say it in five words."}).json()
    hist = c.get(f"/ai/conversations/{conv['id']}/messages").json()
    check("conversation persisted (4 messages)", len(hist) == 4, f"follow-up: {r2.get('content', '')[:120]!r}")

    # 2. streaming
    deltas, done, first = 0, None, None
    t0 = time.perf_counter()
    with c.stream("POST", f"/ai/conversations/{conv['id']}/messages", json={"content": "Count from 1 to 15 separated by commas.", "stream": True}) as s:
        for line in s.iter_lines():
            if not line.startswith("data:"):
                continue
            ev = json.loads(line[5:])
            if ev["type"] == "delta":
                deltas += 1
                first = first or time.perf_counter() - t0
            elif ev["type"] == "done":
                done = ev["message"]
            elif ev["type"] == "error":
                check("streaming", False, ev["message"])
    check("streaming delivered chunks then done", done is not None and deltas >= 1, f"{deltas} chunks, first after {first or 0:.1f}s")

    # 3. consent gate + document RAG with citations
    doc_text = b"LifeOS lease agreement. The monthly rent is 27,500 INR, payable on the 5th of each month. The landlord is Mr. Ananth Rao."
    doc = c.post("/documents", files={"file": ("lease.txt", doc_text, "text/plain")}).json()
    dconv = c.post("/ai/conversations", json={"mode": "documents", "document_ids": [doc["id"]]}).json()
    blocked = c.post(f"/ai/conversations/{dconv['id']}/messages", json={"content": "What is the rent?"})
    check("personal data blocked without consent", blocked.status_code == 403)
    c.patch("/users/me/settings", json={"privacy_ai_use_personal_data": True})
    ans = c.post(f"/ai/conversations/{dconv['id']}/messages", json={"content": "How much is the monthly rent and who is the landlord?"}).json()
    content = ans.get("content", "")
    check("document answer uses the document", "27,500" in content or "27500" in content, content[:200].replace("\n", " "))
    check("answer cites the document", bool(ans.get("sources")) and ans["sources"][0]["id"] == doc["id"], f"sources={[s['ref'] for s in ans.get('sources', [])]}")

    # 4. AI task proposal requires confirmation
    pconv = c.post("/ai/conversations", json={}).json()
    prop = c.post(
        f"/ai/conversations/{pconv['id']}/messages",
        json={"content": "Create a high-priority task called 'Renew passport' due 2027-01-20."},
    ).json()
    actions = prop.get("actions", [])
    check("model proposed an action", bool(actions), f"types={[a['type'] for a in actions]}")
    tasks_before = c.get("/tasks", params={"view": "all"}).json()["total"]
    check("nothing created before confirmation", tasks_before == 0)
    if actions:
        a = actions[0]
        done_msg = c.post(f"/ai/messages/{prop['id']}/actions/{a['id']}", json={"decision": "confirm"}).json()
        executed = next(x for x in done_msg["actions"] if x["id"] == a["id"])
        tasks = c.get("/tasks", params={"view": "all"}).json()["items"]
        check("confirmed action executed once", executed["status"] == "executed" and len(tasks) == 1, f"created {tasks[0]['title']!r} due {tasks[0]['due_date']}" if tasks else "")
        replay = c.post(f"/ai/messages/{prop['id']}/actions/{a['id']}", json={"decision": "confirm"})
        check("replaying a confirmed action is refused", replay.status_code == 400)

    # 5. quick capture + document assist
    qc = c.post("/ai/quick-capture", json={"text": "Remind me tomorrow at 9 AM to review my project"})
    check("quick capture interpreted", qc.status_code == 200 and qc.json()["kind"] in ("reminder", "task"), json.dumps(qc.json())[:200])
    da = c.post(f"/ai/documents/{doc['id']}/assist", json={"task": "key_points"})
    check("document assist (key points)", da.status_code == 200 and len(da.json().get("text", "")) > 20, da.json().get("text", "")[:150].replace("\n", " "))

    # 6. personal mode: the assistant looks up real tasks with read-only tools (Groq function calling)
    c.post("/tasks", json={"title": "Prepare quarterly tax filing", "due_date": "2027-01-15", "priority": "high"})
    tconv = c.post("/ai/conversations", json={"mode": "personal"}).json()
    tr = c.post(f"/ai/conversations/{tconv['id']}/messages", json={"content": "Which of my tasks are about taxes, and when are they due?"}).json()
    tcontent = tr.get("content", "")
    check("personal mode answers from real task data", "tax" in tcontent.lower() and "15" in tcontent, tcontent[:200].replace("\n", " "))

    usage = c.get("/ai/usage").json()
    print("usage this month:", usage)
    c.delete("/users/me", json={"password": "Secret123", "confirm": "DELETE"})  # clean up the throwaway account
    failed = [r for r in results if not r[1]]
    print(f"\n{len(results) - len(failed)}/{len(results)} checks passed")
    return 1 if failed else 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://localhost:8002/api/v1")
    ap.add_argument("--direct", action="store_true", help="call Groq directly instead of a LifeOS API")
    ap.add_argument("--model", default=os.environ.get("GROQ_MODEL", "openai/gpt-oss-120b"))
    ap.add_argument("--key-file", help="read the key from this file, e.g. ../secrets/groq_api_key")
    args = ap.parse_args()
    sys.exit(direct(args.model, args.key_file) if args.direct else live(args.base))
