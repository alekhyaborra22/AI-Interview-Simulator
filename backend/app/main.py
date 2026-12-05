import asyncio
import hmac
import logging
import time
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Header, HTTPException, Query, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from . import db, report
from .config import settings
from .problems import PROBLEMS, public_problem
from .llm import hints
from .ws.handlers import handle_raw, session_view
from .ws.manager import manager

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("interview")


@asynccontextmanager
async def lifespan(app: FastAPI):
    await db.init_db()
    yield


app = FastAPI(title="Interview Simulator", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.origins,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type", "X-Session-Token"],
)


class CreateSession(BaseModel):
    problem_id: str


def token_ok(session: dict | None, token: str) -> bool:
    return session is not None and hmac.compare_digest(session["token"], token or "")


async def require_session(session_id: str, x_session_token: str = Header(default="")) -> dict:
    s = await db.get_session(session_id)
    if not token_ok(s, x_session_token):
        raise HTTPException(404, "session not found")  # same answer for missing or bad token
    return s


@app.get("/api/health")
async def health():
    return {"ok": True}


@app.get("/api/problems")
async def list_problems():
    return [public_problem(p) for p in PROBLEMS.values()]


@app.post("/api/sessions", status_code=201)
async def create_session(body: CreateSession):
    problem = PROBLEMS.get(body.problem_id)
    if problem is None:
        raise HTTPException(404, "unknown problem")
    s = await db.create_session(problem["id"])
    return {
        "session_id": s["id"],
        "token": s["token"],
        "problem": public_problem(problem),
        "duration_s": settings.interview_minutes * 60,
    }


@app.get("/api/sessions/{session_id}")
async def get_session(s: dict = Depends(require_session)):
    return await session_view(s)


@app.post("/api/sessions/{session_id}/end")
async def end_session(s: dict = Depends(require_session)):
    await db.end_session(s["id"])
    await manager.close_session(
        s["id"], final=("interview_ended", {"report": None, "message": "Interview ended."})
    )
    return {"status": "ended"}


@app.post("/api/sessions/{session_id}/report")
async def session_report(s: dict = Depends(require_session)):
    if s["status"] == "active":
        raise HTTPException(409, "End the interview before requesting the report.")
    return await report.get_or_create(s)


@app.websocket("/ws/{session_id}")
async def ws_endpoint(ws: WebSocket, session_id: str, token: str = Query(default="")):
    origin = ws.headers.get("origin")
    if origin and origin not in settings.origins:   # blocks cross-site WebSocket hijacking
        await ws.close(code=1008)
        return
    s = await db.get_session(session_id)
    if not token_ok(s, token):
        await ws.close(code=1008)
        return

    await ws.accept()
    if s["status"] != "active":
        await ws.send_json({"type": "error", "seq": 0, "ts": time.time(),
                            "payload": {"code": "session_ended", "message": "This interview has ended."}})
        await ws.close(code=1000)
        return

    view = await session_view(s)
    state = await manager.attach(session_id, ws, view["code"])
    if state.hint.turns == 0:  # new process or first connect: restore from the database
        state.hint = hints.state_from_level(await db.max_hint_level(session_id))
    await manager.send(state, "session_ready", view)   # includes transcript + code = reconnect replay

    try:
        while True:
            try:
                raw = await asyncio.wait_for(ws.receive_text(), timeout=settings.ws_idle_timeout_s)
            except asyncio.TimeoutError:
                await ws.close(code=4408, reason="idle timeout")
                break
            if len(raw) > settings.max_frame_chars:
                await ws.close(code=1009)
                break
            if not await handle_raw(manager, state, raw):
                break
    except WebSocketDisconnect:
        pass
    except Exception:
        log.exception("websocket error")
    finally:
        await manager.detach(state, ws)
