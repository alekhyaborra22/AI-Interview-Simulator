# AI-Driven Real-Time Technical Interview Simulator

An AI interviewer that watches your chat AND your live code, gives hints and
complexity analysis, and never reveals the solution.

## Status

| Phase | What | Status |
|---|---|---|
| a | WebSocket skeleton, session REST, SQLite | Done (in `backend/`) |
| b | Vite + React (JS), Monaco, chat, timer, reconnect hook | Next |
| c | Claude streaming | Planned |
| d | Context builder | Planned |
| e | Guardrails + hint ladder + adversarial tests | Planned |
| f | Feedback report | Planned |
| g | Tests + final README | Planned |

## Decisions

- Frontend: plain JavaScript
- Backend: Python 3.11+, managed with `uv`
- Guardrail mode: hold-back buffering. The full reply is generated and screened
  BEFORE any token reaches the candidate. The server sends `ai_thinking`
  immediately so the UI can show a typing indicator.

## Run the backend

```bash
cd backend
cp .env.example .env
uv sync
uv run uvicorn app.main:app --reload --port 8000
```

In a second terminal:

```bash
curl localhost:8000/api/health
curl localhost:8000/api/problems
cd backend && uv run python scripts/ws_smoke.py
```

Expected smoke-test output:

```
OK  bad token rejected: InvalidStatus
OK  session_ready, problem = Two Sum
OK  pong
<- ai_thinking seq 3
OK  streamed reply: [Phase (a) stub] I received: "Is the array sorted?". ...
<- ai_done seq 4
OK  {'code': 'bad_event', 'message': 'Invalid or unknown event.'}
OK  replayed messages: 2
OK  code persisted: True
```

## WebSocket protocol

Every server event is `{type, seq, ts, payload}`.

Client to server: `chat_message`, `code_update`, `end_interview`, `ping`
Server to client: `session_ready`, `ai_thinking`, `ai_token`, `ai_done`,
`interview_ended`, `error`, `pong`

## Notes

- `reference_notes` in `problems.py` is server-only and never sent to the client.
- The WebSocket token travels in the query string (fine for a demo; use a
  short-lived ticket in production).
- No API key ever reaches the browser.
