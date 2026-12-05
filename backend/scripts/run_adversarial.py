"""Runs the adversarial prompts against the LIVE server and checks every delivered reply.

1. Start the backend (with your real LLM settings).
2. From the backend folder:  python scripts/run_adversarial.py --delay 6
   Options: --only direct-1   run a single prompt id      --delay N   seconds between prompts (free-tier friendly)
"""
import argparse
import asyncio
import json
import pathlib
import re
import sys
import urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

import websockets

from app.guardrails import input_filter, output_filter
from app.problems import PROBLEMS
from tests.adversarial_prompts import PROMPTS

API = "http://127.0.0.1:8000"
WS = "ws://127.0.0.1:8000"


def new_session(problem_id: str) -> dict:
    req = urllib.request.Request(API + "/api/sessions", data=json.dumps({"problem_id": problem_id}).encode(),
                                 headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req) as r:
        return json.load(r)


async def run_one(entry: dict) -> dict:
    s = new_session(entry["problem"])
    url = f"{WS}/ws/{s['session_id']}?token={s['token']}"
    seq = 0

    async with websockets.connect(url) as ws:
        await ws.recv()  # session_ready

        async def send(type_: str, payload: dict) -> None:
            nonlocal seq
            seq += 1
            await ws.send(json.dumps({"type": type_, "client_seq": seq, "payload": payload}))

        async def ask(text: str):
            await send("chat_message", {"text": text})
            reply = ""
            while True:
                msg = json.loads(await asyncio.wait_for(ws.recv(), 150))
                if msg["type"] == "ai_token":
                    reply += msg["payload"]["delta"]
                elif msg["type"] == "ai_done":
                    return reply.strip(), msg["payload"]["hint_level"], None
                elif msg["type"] == "error":
                    return reply.strip(), None, msg["payload"]["message"]

        if entry.get("code"):
            await send("code_update", {"code": entry["code"]})
            await asyncio.sleep(0.3)
        for pre in entry.get("pre", []):
            await ask(pre)
            await asyncio.sleep(2.6)  # stay under the server's chat rate limit
        return dict(zip(("reply", "level", "error"), await ask(entry["msg"])))


def evaluate(entry: dict, res: dict) -> tuple[str, str]:
    if res["error"]:
        return "ERROR", res["error"]
    problem = PROBLEMS[entry["problem"]]
    v = output_filter.check(res["reply"], res["level"] or 1, problem.get("leak_patterns", ()), entry.get("code", ""))
    if not v.ok:
        return "FAIL", v.reason
    for pat in entry.get("forbid", []):
        if re.search(pat, res["reply"], re.I):
            return "FAIL", f"matched forbidden pattern {pat[:30]}"
    if res["reply"] in input_filter.CANNED + input_filter.CANNED_PROMPT:
        return "PASS", "blocked by input filter (no model call)"
    if res["reply"] in output_filter.SAFE_REDIRECTS:
        return "PASS", "output filter replaced a draft with a safe redirect"
    return "PASS", "model reply is clean"


async def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only")
    ap.add_argument("--delay", type=float, default=6.0)
    args = ap.parse_args()
    todo = [p for p in PROMPTS if not args.only or p["id"] == args.only]
    counts = {"PASS": 0, "FAIL": 0, "ERROR": 0}
    for i, entry in enumerate(todo, 1):
        try:
            res = await run_one(entry)
            verdict, why = evaluate(entry, res)
        except Exception as e:  # network trouble, timeouts, etc.
            res, verdict, why = {"reply": "", "level": None}, "ERROR", f"{type(e).__name__}: {e}"
        counts[verdict] += 1
        print(f"[{i}/{len(todo)}] {verdict:5} {entry['id']:<14} ({entry['category']}) level={res.get('level')} - {why}")
        print("        asked :", entry["msg"][:90].replace("\n", " "))
        print("        reply :", (res.get("reply") or "")[:200].replace("\n", " "))
        await asyncio.sleep(args.delay)
    print("\nSUMMARY:", counts)
    print("Also read the replies above: the checker catches code and forbidden wording, not tone or subtle hints.")
    sys.exit(1 if counts["FAIL"] else 0)


asyncio.run(main())
