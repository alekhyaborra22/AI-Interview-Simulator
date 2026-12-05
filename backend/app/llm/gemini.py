"""Streaming client for the Gemini Developer API (plain REST over httpx).

The API key travels in a header, never in the URL, so it cannot leak into logs.
"""
import asyncio
import json
import logging
from collections.abc import AsyncIterator

import httpx

from ..config import settings
from .errors import LLMError

log = logging.getLogger("interview.gemini")

BASE = "https://generativelanguage.googleapis.com/v1beta"
RETRY_DELAYS = (1.0, 3.0)  # retry rate limits / server errors twice before giving up


class _Retry(Exception):
    def __init__(self, err: LLMError):
        self.err = err


def extract_text(obj: dict) -> str:
    """Pull the visible text out of one streamed chunk (skips 'thought' parts)."""
    out: list[str] = []
    for cand in obj.get("candidates") or []:
        for part in (cand.get("content") or {}).get("parts") or []:
            if part.get("thought"):
                continue
            text = part.get("text")
            if text:
                out.append(text)
    return "".join(out)


def classify(status: int, body: str, model: str) -> LLMError:
    try:
        msg = (json.loads(body).get("error") or {}).get("message", "")
    except ValueError:
        msg = ""
    log.warning("Gemini HTTP %s: %s", status, msg[:300])
    if status in (400, 401, 403) and ("API key" in msg or status in (401, 403)):
        return LLMError("Gemini rejected the API key. Check GEMINI_API_KEY in backend/.env and restart the server.")
    if status == 400:
        return LLMError(f"Gemini rejected the request: {msg[:200]}")
    if status == 404:
        return LLMError(f"Model '{model}' was not found. Run scripts/check_gemini.py to see which models your key can use.")
    if status == 429:
        return LLMError("The free-tier rate limit was reached. Wait about a minute and send your message again.", retryable=True)
    if status >= 500:
        return LLMError("Gemini is temporarily unavailable. Please try again.", retryable=True)
    return LLMError(f"Unexpected Gemini error ({status}).")


async def _once(url: str, headers: dict, body: dict, model: str) -> AsyncIterator[str]:
    started = False
    timeout = httpx.Timeout(settings.llm_timeout_s, connect=10.0)
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            async with client.stream("POST", url, headers=headers, json=body) as resp:
                if resp.status_code != 200:
                    raw = (await resp.aread()).decode("utf-8", "replace")
                    err = classify(resp.status_code, raw, model)
                    if err.retryable:
                        raise _Retry(err)
                    raise err
                async for line in resp.aiter_lines():
                    if not line.startswith("data:"):
                        continue
                    data = line[5:].strip()
                    if not data or data == "[DONE]":
                        continue
                    try:
                        obj = json.loads(data)
                    except ValueError:
                        continue
                    text = extract_text(obj)
                    if text:
                        started = True
                        yield text
                if not started:
                    raise LLMError("The model returned an empty reply (it may have been blocked). Try rephrasing.")
    except httpx.HTTPError as e:
        log.warning("Gemini network error: %s", type(e).__name__)
        if started:
            raise LLMError("The connection to Gemini was lost mid-reply. Please try again.")
        raise _Retry(LLMError("Cannot reach Gemini. Check your internet connection and try again.", retryable=True))


async def stream(
    system: str, contents: list[dict], model: str | None = None, temperature: float | None = None,
    max_tokens: int | None = None,
) -> AsyncIterator[str]:
    key = settings.gemini_api_key.strip()
    if not key:
        raise LLMError("GEMINI_API_KEY is empty. Add it to backend/.env and restart the server.")
    model = model or settings.gemini_model
    url = f"{BASE}/models/{model}:streamGenerateContent?alt=sse"
    headers = {"x-goog-api-key": key, "Content-Type": "application/json"}
    body = {
        "systemInstruction": {"parts": [{"text": system}]},
        "contents": contents,
        "generationConfig": {
            "temperature": 0.5 if temperature is None else temperature,
            "maxOutputTokens": max_tokens or settings.max_reply_tokens,
        },
    }
    attempt = 0
    while True:
        try:
            async for text in _once(url, headers, body, model):
                yield text
            return
        except _Retry as r:
            if attempt >= len(RETRY_DELAYS):
                raise r.err
            await asyncio.sleep(RETRY_DELAYS[attempt])
            attempt += 1
