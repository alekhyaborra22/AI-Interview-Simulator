"""Checks your Gemini key and shows which models it can use.
Run from the backend folder:  python scripts/check_gemini.py
"""
import asyncio
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

import httpx

from app.config import settings
from app.llm import gemini
from app.llm.errors import LLMError


async def try_model(model: str) -> None:
    parts = []
    try:
        async for chunk in gemini.stream("Reply with one short friendly sentence.", [{"role": "user", "parts": [{"text": "Say hello."}]}], model):
            parts.append(chunk)
        print(f"  OK   {model}: {''.join(parts).strip()[:100]}")
    except LLMError as e:
        print(f"  FAIL {model}: {e.user_message}")


async def main() -> None:
    key = settings.gemini_api_key.strip()
    print("Provider:", settings.llm_provider)
    print("API key present:", bool(key), "(never printed)")
    if not key:
        print("Add GEMINI_API_KEY=... to backend/.env and run again.")
        return
    async with httpx.AsyncClient(timeout=20) as c:
        r = await c.get(f"{gemini.BASE}/models", params={"pageSize": 200}, headers={"x-goog-api-key": key})
    if r.status_code != 200:
        print("Could not list models. HTTP", r.status_code, "- the key is probably wrong or not enabled.")
        return
    names = sorted(
        m["name"].removeprefix("models/")
        for m in r.json().get("models", [])
        if "generateContent" in m.get("supportedGenerationMethods", []) and "gemini" in m["name"]
    )
    print("\nGemini text models your key lists:")
    for n in names:
        print("  ", n)
    print("\nTesting the models set in .env:")
    for model in dict.fromkeys([settings.gemini_model, settings.gemini_judge_model]):
        await try_model(model)
    print("\nIf a model FAILS with a rate-limit or not-found message, pick another name from the list")
    print("and set GEMINI_MODEL=... in backend/.env.")


asyncio.run(main())
