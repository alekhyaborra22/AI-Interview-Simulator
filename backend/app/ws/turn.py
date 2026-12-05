"""One AI turn: hints -> input scan -> draft -> output review (+1 regeneration) -> deliver.

Hold-back buffering: nothing is shown to the candidate until the reply has passed review.
"""
import asyncio
import logging
import re
import time
import uuid

from .. import db
from ..config import settings
from ..guardrails import input_filter, judge, output_filter
from ..llm import analysis, hints
from ..llm.client import stream_chat
from ..llm.context import build_request
from ..llm.errors import LLMError
from ..problems import PROBLEMS
from .manager import ConnectionManager, SessionState

log = logging.getLogger("interview.turn")

SNAPSHOT_LIMIT = 8
REGEN_NOTE = (
    "\nSECURITY NOTE FROM THE SERVER: your previous draft was rejected because it revealed too much. "
    "Write a NEW reply that only asks one short guiding question about the candidate's own approach. "
    "Do not mention this note.\n"
)


async def _collect(system: str, contents: list[dict]) -> str:
    parts: list[str] = []
    async for chunk in stream_chat(system, contents):
        parts.append(chunk)
    text = "".join(parts).strip()
    if not text:
        raise LLMError("The model returned an empty reply. Please try again.")
    return text


async def _produce(state: SessionState, user_text: str) -> tuple[str, int]:
    sid = state.session_id
    s = await db.get_session(sid)
    problem = PROBLEMS[s["problem_id"]]
    history = await db.list_messages(sid)
    now = time.time()
    rows = await db.recent_snapshots(sid, SNAPSHOT_LIMIT)
    snaps = analysis.with_baseline(rows, problem["starter_code"], s["started_at"], SNAPSHOT_LIMIT)
    duration = settings.interview_minutes * 60
    elapsed = int(now - s["started_at"])

    # 1) Server-enforced hint ladder
    level, reasons = hints.update(
        state.hint, user_text,
        idle_s=analysis.idle_seconds(snaps, now, s["started_at"]),
        time_left_frac=max(0, duration - elapsed) / duration,
    )
    await db.add_hint_event(sid, level)
    log.info("hint level %s (%s)", level, "; ".join(reasons) or "no stuck signals")

    # 2) Input scan
    scan = input_filter.scan_message(user_text)
    flags = list(scan.flags) + [f for f in input_filter.scan_code(state.last_code) if f not in scan.flags]
    if flags:
        await db.add_guardrail_event(sid, "input_flag", ",".join(flags))
    if scan.strong:
        return input_filter.canned_reply(scan, user_text), level  # no model call at all

    # 3) Draft -> review, with one regeneration before the safe redirect
    for attempt in range(settings.guard_regenerate + 1):
        system, contents = build_request(
            problem, history, user_text, state.last_code, snaps,
            elapsed_s=elapsed, duration_s=duration, now=now, started_at=s["started_at"],
            hint_level=level, security_flags=flags, extra_system=REGEN_NOTE if attempt else "",
        )
        draft = await _collect(system, contents)
        verdict = await judge.review(draft, level, problem, user_text, state.last_code)
        if verdict.ok:
            return draft, level
        log.warning("reply blocked at %s: %s", verdict.stage, verdict.reason)
        await db.add_guardrail_event(sid, "output_blocked", f"{verdict.stage}: {verdict.reason}")
    return output_filter.safe_redirect(user_text), level


async def run_turn(mgr: ConnectionManager, state: SessionState, user_text: str) -> None:
    turn_id = uuid.uuid4().hex[:8]
    delivered: list[str] = []
    completed = False
    level = state.hint.level
    try:
        await mgr.send(state, "ai_thinking", {"turn_id": turn_id})
        reply, level = await asyncio.wait_for(_produce(state, user_text), timeout=settings.turn_timeout_s)
        for chunk in re.findall(r"\S+\s*", reply):
            if not await mgr.send(state, "ai_token", {"turn_id": turn_id, "delta": chunk}):
                break  # client went away mid-delivery
            delivered.append(chunk)
            await asyncio.sleep(0.02)
        else:
            completed = True
    except asyncio.CancelledError:
        raise
    except LLMError as e:
        await mgr.send(state, "error", {"code": "llm_error", "message": e.user_message})
    except TimeoutError:
        await mgr.send(state, "error", {"code": "llm_error", "message": "The interviewer took too long to answer. Please try again."})
    except Exception:
        log.exception("turn failed")
        await mgr.send(state, "error", {"code": "turn_failed", "message": "The interviewer hit an error."})
    finally:
        text = "".join(delivered)
        if text:
            await db.add_message(state.session_id, "interviewer", text, turn_id, interrupted=not completed)
    if completed:
        await mgr.send(state, "ai_done", {"turn_id": turn_id, "hint_level": level})
