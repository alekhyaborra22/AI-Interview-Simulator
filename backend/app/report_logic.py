"""Pure scoring logic for the feedback report. No network, no database.

The LLM writes the qualitative assessment and four sub-scores. EVERYTHING that decides the
final number is computed here, so no text in the transcript can talk its way to a high score:
  - hint usage is computed from the real hint log,
  - caps override the LLM when there is no working code, invalid syntax, or no communication,
  - the overall score is a weighted average calculated in code.
"""
import json
import math
import re
from collections import Counter

WEIGHTS = {"approach": 0.30, "code_quality": 0.25, "complexity": 0.20, "communication": 0.15, "hint_usage": 0.10}
ORDER = ["approach", "communication", "hint_usage", "code_quality", "complexity"]
LABELS = {
    "approach": "Problem-solving approach",
    "communication": "Communication",
    "hint_usage": "Hint usage",
    "code_quality": "Code quality",
    "complexity": "Final complexity",
}
DISCLAIMER = (
    "Your code was reviewed by an AI but never executed, so correctness is not verified. "
    "Scores are an estimate to guide practice, not a hiring decision."
)
_BASE_BY_LEVEL = {1: 10.0, 2: 8.5, 3: 6.5, 4: 4.5}


def _txt(v, n: int) -> str:
    return re.sub(r"\s+", " ", str(v)).strip()[:n] if v is not None else ""


def _score(v):
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
        return None
    return round(max(0.0, min(10.0, float(v))), 1)


# ---------- hint usage (deterministic) ----------

def hint_usage_section(levels: list[int], solution_requests: int) -> dict:
    turns = Counter(max(1, min(int(l), 4)) for l in levels)
    max_level = max(turns) if turns else 1
    heavy = sum(n for lvl, n in turns.items() if lvl >= 3)
    p_heavy = min(2.0, 0.5 * max(0, heavy - 1))
    p_ask = min(1.5, 0.5 * solution_requests)
    score = round(max(0.0, _BASE_BY_LEVEL[max_level] - p_heavy - p_ask), 1)

    if max_level == 1:
        summary = "You needed nothing beyond clarifying questions from the interviewer."
    else:
        summary = f"The highest hint level reached was {max_level} of 4, and {heavy} turn(s) were spent at level 3 or above."
    evidence = [f"Turns by level: " + ", ".join(f"L{l}: {turns.get(l, 0)}" for l in (1, 2, 3, 4))]
    if p_heavy:
        evidence.append(f"Many turns at level 3 or above: -{p_heavy:g}")
    if solution_requests:
        evidence.append(f"Asked the interviewer for the full solution {solution_requests} time(s): -{p_ask:g}")
    return {
        "score": score,
        "summary": summary,
        "evidence": evidence,
        "details": {"max_level": max_level, "turns_by_level": {str(l): turns.get(l, 0) for l in (1, 2, 3, 4)},
                    "solution_requests": solution_requests},
    }


# ---------- parsing and validating the model's JSON ----------

def extract_json(text: str) -> dict | None:
    t = re.sub(r"^```[a-zA-Z]*\s*|\s*```$", "", text.strip())
    a, b = t.find("{"), t.rfind("}")
    if a == -1 or b <= a:
        return None
    try:
        obj = json.loads(t[a:b + 1])
    except ValueError:
        return None
    return obj if isinstance(obj, dict) else None


def _complexity_text(v) -> str:
    s = _txt(v, 40)
    return s if re.fullmatch(r"O\([^()\n]{1,30}\)(?: per operation)?", s) else "not determined"


def _section(raw) -> dict | None:
    if not isinstance(raw, dict):
        return None
    score = _score(raw.get("score"))
    if score is None:
        return None
    ev = raw.get("evidence")
    evidence = [t for t in (_txt(x, 200) for x in ev[:3]) if t] if isinstance(ev, list) else []
    return {"score": score, "summary": _txt(raw.get("summary"), 400), "evidence": evidence}


def _items(raw) -> list[str]:
    return [t for t in (_txt(x, 220) for x in raw[:3]) if t] if isinstance(raw, list) else []


def clean_llm_report(obj: dict | None) -> dict | None:
    """Returns {'sections': {...4 sections}, 'strengths': [...], 'improvements': [...]} or None."""
    if not isinstance(obj, dict):
        return None
    sections = {}
    for key in ("approach", "communication", "code_quality", "complexity"):
        sec = _section(obj.get(key))
        if sec is None:
            return None
        sections[key] = sec
    cx = obj["complexity"]
    sections["complexity"]["time"] = _complexity_text(cx.get("time"))
    sections["complexity"]["space"] = _complexity_text(cx.get("space"))
    return {"sections": sections, "strengths": _items(obj.get("strengths")), "improvements": _items(obj.get("improvements"))}


# ---------- caps, overall score, verdict ----------

def apply_caps(sections: dict, facts: dict, stats: dict) -> None:
    """Overrides the model where the evidence makes a high score impossible. Mutates `sections`."""
    def cap(key: str, limit: float, why: str) -> None:
        sec = sections[key]
        if sec["score"] > limit:
            sec["score"] = limit
        sec["cap_note"] = why

    no_code = stats.get("is_starter") or stats.get("code_edits", 0) == 0 or facts.get("stub_only")
    if no_code:
        cap("code_quality", 0.0, "No working code was written.")
        cap("complexity", 0.0, "No working code was written, so no complexity could be assessed.")
        sections["complexity"]["time"] = sections["complexity"]["space"] = "not determined"
        cap("approach", 3.0, "Capped because no working code was written.")
    elif facts.get("syntax_ok") is False:
        cap("code_quality", 3.0, "The final code has a syntax error.")
        cap("complexity", 3.0, "The final code has a syntax error.")
    if stats.get("candidate_messages", 0) == 0:
        cap("communication", 2.0, "No messages were sent to the interviewer.")


def overall_score(sections: dict) -> float:
    return round(sum(WEIGHTS[k] * sections[k]["score"] for k in WEIGHTS), 1)


def verdict(score: float) -> str:
    if score >= 8.5:
        return "Excellent"
    if score >= 7.0:
        return "Strong"
    if score >= 5.5:
        return "Solid"
    if score >= 4.0:
        return "Developing"
    return "Needs more practice"
