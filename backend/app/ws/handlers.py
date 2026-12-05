import json
import logging
import time

from pydantic import ValidationError
import asyncio

from .. import db
from ..config import settings
from ..models import ChatPayload, ClientEvent, CodePayload
from ..problems import PROBLEMS, public_problem
from .manager import ConnectionManager, SessionState
from .turn import run_turn

log = logging.getLogger("interview.handlers")


async def session_view(s: dict) -> dict:
    problem = PROBLEMS[s["problem_id"]]
    end = s["ended_at"] or time.time()
    messages = await db.list_messages(s["id"])
    return {
        "session_id": s["id"],
        "status": s["status"],
        "problem": public_problem(problem),
        "started_at": s["started_at"],
        "elapsed_s": int(end - s["started_at"]),
        "duration_s": settings.interview_minutes * 60,
        "code": await db.latest_snapshot(s["id"]) or problem["starter_code"],
        "hint_level": max(1, await db.max_hint_level(s["id"])),
        "transcript": [
            {"role": m["role"], "content": m["content"], "interrupted": bool(m["interrupted"])}
            for m in messages
        ],
    }


async def handle_raw(mgr: ConnectionManager, state: SessionState, raw: str) -> bool:
    """Process one inbound frame. Returns False when the connection should close."""
    try:
        ev = ClientEvent.model_validate(json.loads(raw))
    except (ValueError, ValidationError):
        await mgr.send(state, "error", {"code": "bad_event", "message": "Invalid or unknown event."})
        return True

    if ev.type == "ping":
        await mgr.send(state, "pong", {"t": ev.payload.get("t")})
        return True

    # Ordering: drop stale or duplicate frames.
    if ev.client_seq is not None:
        if ev.client_seq <= state.last_client_seq:
            return True
        state.last_client_seq = ev.client_seq

    if ev.type == "code_update":
        await on_code_update(mgr, state, ev.payload)
    elif ev.type == "chat_message":
        await on_chat_message(mgr, state, ev.payload)
    elif ev.type == "end_interview":
        await on_end(mgr, state)
        return False
    return True


async def on_code_update(mgr: ConnectionManager, state: SessionState, payload: dict) -> None:
    if not state.code_bucket.allow():
        return  # flood protection; the debounced final snapshot still arrives
    try:
        p = CodePayload.model_validate(payload)
    except ValidationError:
        await mgr.send(
            state, "error",
            {"code": "code_too_large",
             "message": f"Code must be at most {settings.max_code_chars} characters."},
        )
        return
    if p.code == state.last_code:
        return
    state.last_code = p.code
    await db.add_snapshot(state.session_id, p.code)


async def on_chat_message(mgr: ConnectionManager, state: SessionState, payload: dict) -> None:
    try:
        p = ChatPayload.model_validate(payload)
    except ValidationError:
        await mgr.send(
            state, "error",
            {"code": "bad_chat",
             "message": f"Message must be 1 to {settings.max_chat_chars} characters."},
        )
        return
    text = p.text.strip()
    if not text:
        await mgr.send(state, "error", {"code": "bad_chat", "message": "Message is empty."})
        return
    if not state.chat_limiter.allow():
        await db.add_guardrail_event(state.session_id, "rate_limited", "chat")
        await mgr.send(state, "error", {"code": "rate_limited", "message": "You are sending messages too quickly. Please wait a moment."})
        return
    if state.current_turn and not state.current_turn.done():
        await mgr.send(
            state, "error",
            {"code": "turn_in_progress", "message": "Wait for the interviewer to finish."},
        )
        return
    await db.add_message(state.session_id, "candidate", text)
    state.current_turn = asyncio.create_task(run_turn(mgr, state, text))


async def on_end(mgr: ConnectionManager, state: SessionState) -> None:
    await db.end_session(state.session_id)
    await mgr.close_session(
        state.session_id,
        final=("interview_ended",
               {"report": None, "message": "Interview ended. Reports arrive in Phase (f)."}),
    )
