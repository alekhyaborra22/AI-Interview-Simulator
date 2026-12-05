"""Offline scripted interviewer. Free, no key. Set LLM_PROVIDER=mock to use it."""
import asyncio
from collections.abc import AsyncIterator

MOCK_REPORT = '''{
 "approach": {"score": 6, "summary": "Placeholder assessment from the offline mock provider.", "evidence": ["Mock evidence only."]},
 "communication": {"score": 6, "summary": "Placeholder assessment from the offline mock provider.", "evidence": []},
 "code_quality": {"score": 6, "summary": "Placeholder assessment from the offline mock provider.", "evidence": []},
 "complexity": {"score": 6, "time": "O(n)", "space": "O(n)", "summary": "Placeholder assessment from the offline mock provider.", "evidence": []},
 "strengths": ["This is a mock report. Switch LLM_PROVIDER to gemini for a real one."],
 "improvements": ["Scores here are placeholders and mean nothing."]
}'''

HINTS = [
    "Thanks for the question. Before we dive in, what input sizes and edge cases do you expect this to handle?",
    "Good start. Think about what work your code repeats on every pass. Is any of it avoidable?",
    "Consider what kind of structure gives you very fast lookups. What would you need to remember as you go?",
    "Looking at your current approach, how does the running time grow as the input doubles, and how much extra memory do you use?",
]


async def stream(
    system: str, contents: list[dict], model: str | None = None, temperature: float | None = None,
    max_tokens: int | None = None,
) -> AsyncIterator[str]:
    if "interview evaluator" in system.lower():  # the report prompt
        yield MOCK_REPORT
        return
    turns = sum(1 for c in contents if c["role"] == "user")
    text = HINTS[(max(turns, 1) - 1) % len(HINTS)]
    for word in text.split(" "):
        await asyncio.sleep(0.01)
        yield word + " "
