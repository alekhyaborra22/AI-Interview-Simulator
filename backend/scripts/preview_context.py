"""Shows exactly what the interviewer receives. Needs no key and no network.
Run from the backend folder:  python scripts/preview_context.py
"""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from app.llm import analysis
from app.llm.context import build_request

problem = {
    "title": "Two Sum", "difficulty": "Easy",
    "statement": "Return the indices of the two numbers that add up to target.",
    "starter_code": "def two_sum(nums, target):\n    pass\n",
    "reference_notes": "(private notes appear in the system prompt only)",
}
now, started = 10_000.0, 10_000.0 - 18 * 60
rows = [
    {"code": "def two_sum(nums, target):\n    for i in range(len(nums)):\n        pass\n", "created_at": now - 200},
    {"code": "def two_sum(nums, target):\n    for i in range(len(nums)):\n        for j in range(i + 1, len(nums)):\n            if nums[i] + nums[j] == target:\n                return [i, j]\n", "created_at": now - 95},
]
snaps = analysis.with_baseline(rows, problem["starter_code"], started, 8)
history = [
    {"role": "candidate", "content": "Hi"},
    {"role": "interviewer", "content": "Hello! Walk me through your first idea."},
    {"role": "candidate", "content": "How is my code?"},
]
system, contents = build_request(problem, history, "How is my code?", rows[-1]["code"], snaps, 18 * 60, 45 * 60, now, started, hint_level=2)
print("=== SYSTEM PROMPT (first 400 chars) ===")
print(system[:400], "...\n")
print("=== LAST USER MESSAGE (what Gemini sees this turn) ===")
print(contents[-1]["parts"][0]["text"])
