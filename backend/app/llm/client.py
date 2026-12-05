"""One entry point for all providers. The rest of the app never knows which is active."""
from collections.abc import AsyncIterator

from ..config import settings
from . import gemini, mock
from .errors import LLMError


async def stream_chat(
    system: str, contents: list[dict], model: str | None = None, temperature: float | None = None,
    max_tokens: int | None = None,
) -> AsyncIterator[str]:
    provider = settings.llm_provider.strip().lower()
    if provider == "gemini":
        impl = gemini.stream
    elif provider == "mock":
        impl = mock.stream
    else:
        raise LLMError(f"Unknown LLM_PROVIDER '{settings.llm_provider}'. Use 'gemini' or 'mock'.")
    async for chunk in impl(system, contents, model, temperature, max_tokens):
        yield chunk
