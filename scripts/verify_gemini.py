"""Live Gemini verification against a running LifeOS API (manual; uses real API quota).

Usage (from backend/, with the API running and GEMINI_API_KEY set *for the API process*):
    .venv/Scripts/python ../scripts/verify_gemini.py --base http://localhost:8001/api/v1
    .venv/Scripts/python ../scripts/verify_gemini.py --invalid-key   # direct provider call, fake key

It registers a throwaway user, then checks: status, plain chat, conversation persistence,
streaming (SSE), consent gate, document RAG with citations, AI task proposals, that nothing
is created before confirmation, confirmation, quick capture and document assist. It prints
the real model output so a human can judge quality; nothing is simulated.
"""

import argparse
import json
import sys
import time
import uuid

import httpx

results: list[tuple[str, bool, str]] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    results.append((name, ok, detail))
    print(f"[{'PASS' if ok else 'FAIL'}] {name}{' - ' + detail if detail else ''}")


def invalid_key() -> int:
    sys.path.insert(0, ".")
    from app.services.ai.provider import AIError, ChatMessage, GeminiProvider

    p = GeminiProvider("AIza" + "x" * 35, "gemini-2.5-flash", "gemini-embedding-001")
    try:
        p.generate([ChatMessage("user", "ping")])
        check("invalid key rejected", False, "unexpectedly succeeded")
    except AIError as e:
        check("invalid key rejected by Google and mapped", e.code == "ai_provider_error", f"{e.code}: {e.message}")
    return 0 if all(r[1] for r in results) else 1


def live(base: str) -> int:
    c = httpx.Client(base_url=base, timeout=120)
    email = f"gemini-check-{uuid.uuid4().hex[:8]}@example.com"
    tok = c.post("/auth/register", json={"email": email, "password": "Secret123", "full_name": "Gem Check"}).json()["access_token"]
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

    usage = c.get("/ai/usage").json()
    print("usage this month:", usage)
    c.delete("/users/me", json={"password": "Secret123", "confirm": "DELETE"})  # clean up the throwaway account
    failed = [r for r in results if not r[1]]
    print(f"\n{len(results) - len(failed)}/{len(results)} checks passed")
    return 1 if failed else 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://localhost:8001/api/v1")
    ap.add_argument("--invalid-key", action="store_true")
    args = ap.parse_args()
    sys.exit(invalid_key() if args.invalid_key else live(args.base))
