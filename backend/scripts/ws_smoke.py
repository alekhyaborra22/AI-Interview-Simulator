import asyncio
import json
import urllib.request

import websockets

API = "http://127.0.0.1:8000"


def post(path: str, body: dict) -> dict:
    req = urllib.request.Request(
        API + path, data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json"}, method="POST",
    )
    with urllib.request.urlopen(req) as r:
        return json.load(r)


async def main() -> None:
    s = post("/api/sessions", {"problem_id": "two-sum"})
    url = f"ws://127.0.0.1:8000/ws/{s['session_id']}?token={s['token']}"

    # 1) A wrong token must be rejected
    try:
        async with websockets.connect(url.replace(s["token"], "wrong")):
            print("FAIL: bad token accepted")
    except Exception as e:
        print("OK  bad token rejected:", type(e).__name__)

    # 2) Happy path
    async with websockets.connect(url) as ws:
        ready = json.loads(await ws.recv())
        print("OK  session_ready, problem =", ready["payload"]["problem"]["title"])

        await ws.send(json.dumps({"type": "ping", "payload": {"t": 1}}))
        print("OK ", json.loads(await ws.recv())["type"])

        code = "def two_sum(nums, target):\n    seen = {}\n"
        await ws.send(json.dumps({"type": "code_update", "client_seq": 1, "payload": {"code": code}}))
        await ws.send(json.dumps({"type": "chat_message", "client_seq": 2,
                                  "payload": {"text": "Is the array sorted?"}}))
        text = ""
        while True:
            msg = json.loads(await ws.recv())
            if msg["type"] == "ai_token":
                text += msg["payload"]["delta"]
            else:
                print("<-", msg["type"], "seq", msg["seq"])
            if msg["type"] == "ai_done":
                break
        print("OK  streamed reply:", text)

        # 3) Bad event -> error, connection stays open
        await ws.send(json.dumps({"type": "nope"}))
        print("OK ", json.loads(await ws.recv())["payload"])

    # 4) Reconnect: transcript and code must be replayed
    async with websockets.connect(url) as ws:
        ready = json.loads(await ws.recv())["payload"]
        print("OK  replayed messages:", len(ready["transcript"]))
        print("OK  code persisted:", "seen = {}" in ready["code"])


asyncio.run(main())
