import asyncio
import time
from dataclasses import dataclass, field

from fastapi import WebSocket

from ..guardrails.rate_limit import ChatLimiter, TokenBucket
from ..llm.hints import HintState


@dataclass
class SessionState:
    session_id: str
    ws: WebSocket | None = None
    seq: int = 0                 # outbound sequence number (server -> client)
    last_client_seq: int = 0     # highest inbound client_seq accepted
    last_code: str = ""
    current_turn: asyncio.Task | None = None
    send_lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    hint: HintState = field(default_factory=HintState)
    chat_limiter: ChatLimiter = field(default_factory=ChatLimiter)
    code_bucket: TokenBucket = field(default_factory=lambda: TokenBucket(10, 4.0))


class ConnectionManager:
    def __init__(self) -> None:
        self.sessions: dict[str, SessionState] = {}

    async def attach(self, session_id: str, ws: WebSocket, last_code: str) -> SessionState:
        state = self.sessions.setdefault(session_id, SessionState(session_id))
        old = state.ws
        if old is not None and old is not ws:
            try:
                await old.close(code=4000, reason="replaced by a newer connection")
            except Exception:
                pass
        self._cancel_turn(state)
        state.ws = ws
        state.last_client_seq = 0  # the client's counter restarts per connection
        state.last_code = last_code
        return state

    async def detach(self, state: SessionState, ws: WebSocket) -> None:
        if state.ws is ws:
            state.ws = None
            self._cancel_turn(state)  # in-flight turn is saved as "interrupted"

    async def send(self, state: SessionState, type_: str, payload: dict) -> bool:
        ws = state.ws
        if ws is None:
            return False
        async with state.send_lock:
            state.seq += 1
            try:
                await ws.send_json(
                    {"type": type_, "seq": state.seq, "ts": time.time(), "payload": payload}
                )
                return True
            except Exception:
                return False

    async def close_session(self, session_id: str, final: tuple[str, dict] | None = None) -> None:
        state = self.sessions.get(session_id)
        if state is None:
            return
        if final is not None:
            await self.send(state, *final)
        self._cancel_turn(state)
        self.sessions.pop(session_id, None)
        ws, state.ws = state.ws, None
        if ws is not None:
            try:
                await ws.close(code=1000)
            except Exception:
                pass

    @staticmethod
    def _cancel_turn(state: SessionState) -> None:
        if state.current_turn and not state.current_turn.done():
            state.current_turn.cancel()


manager = ConnectionManager()
