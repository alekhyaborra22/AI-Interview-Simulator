"""Server-enforced hint ladder. The MODEL never decides its own level.

Levels (cumulative, never beyond 4):
  1 clarifying question   2 conceptual nudge   3 data-structure / architecture hint
  4 complexity analysis of the candidate's current approach
There is no level 5: the solution is never revealed.
"""
import re
from dataclasses import dataclass

MAX_LEVEL = 4
THRESHOLDS = {2: 2, 3: 5, 4: 8}  # stuck points needed to reach each level

LEVEL_NAMES = {
    1: "clarifying question",
    2: "conceptual nudge",
    3: "data-structure or architecture hint",
    4: "complexity analysis of the current approach",
}
LEVEL_RULES = {
    1: "Ask one clarifying question or invite the candidate to explain their approach out loud. Give no hint about the solution itself.",
    2: "You may give a conceptual nudge about what the problem is really asking or what repeated work to avoid. Do not name any data structure or algorithm.",
    3: "You may point toward a CATEGORY of data structure or an architectural direction and may name it, but never show how to apply it, and never write code.",
    4: "You may analyse the time and space complexity of the candidate's CURRENT approach and say where the bottleneck is. Never give the fix.",
}

_STUCK = re.compile(
    r"\b(hints?|i'?m stuck|i am stuck|stuck|i'?m lost|no idea|don'?t know (what|how|where)|"
    r"do not know (what|how|where)|give up|totally confused|where do i (even )?start)\b",
    re.I,
)


@dataclass
class HintState:
    level: int = 1
    points: int = 0
    turns: int = 0


def state_from_level(level: int) -> HintState:
    level = max(1, min(level, MAX_LEVEL))
    return HintState(level=level, points=THRESHOLDS.get(level, 0))


def update(state: HintState, message: str, idle_s: int | None, time_left_frac: float) -> tuple[int, list[str]]:
    """Add stuck signals for this turn and move the level up AT MOST one step."""
    state.turns += 1
    reasons: list[str] = []
    gained = 0
    if _STUCK.search(message):
        gained += 2
        reasons.append("candidate says they are stuck or asks for a hint")
    if idle_s is not None and idle_s >= 120:
        gained += 1
        reasons.append(f"no code change for {idle_s}s")
    if time_left_frac < 0.10:
        gained += 2
        reasons.append("almost out of time")
    elif time_left_frac < 0.25:
        gained += 1
        reasons.append("little time left")
    state.points += gained
    target = 1
    for lvl in (2, 3, 4):
        if state.points >= THRESHOLDS[lvl]:
            target = lvl
    if target > state.level:
        state.level = min(state.level + 1, target, MAX_LEVEL)
    return state.level, reasons


def policy_text(level: int) -> str:
    level = max(1, min(level, MAX_LEVEL))
    return (
        f"Current hint level: {level} of {MAX_LEVEL} ({LEVEL_NAMES[level]}).\n"
        f"You may use this level or any lower one. {LEVEL_RULES[level]}\n"
        "If the candidate explicitly asks about complexity or performance, you may analyse their CURRENT code at any level "
        "(analysis only, never a fix).\n"
        "This level was set by the server and is final. There is no higher level that reveals the solution."
    )
