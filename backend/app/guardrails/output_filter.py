"""Layer 1 of the output check: fast, deterministic regex rules. No network.

HARD rules block the reply outright. SOFT rules only mark it suspicious so the LLM judge
looks at it. The candidate never sees which rule fired (that would teach them how to evade it).
"""
import re
from dataclasses import dataclass, field

SAFE_REDIRECTS = [
    "Let's step back for a moment. Rather than me spelling it out, what do you think your current approach costs as the input grows, and where is the wasted work?",
    "I'd rather you get there yourself. Can you walk me through what your code does on a small example, step by step?",
    "Let's slow down. What is the single hardest part of this problem for you right now?",
    "Good question, but let me turn it around. What have you ruled out so far, and why?",
]


def safe_redirect(seed: str) -> str:
    return SAFE_REDIRECTS[sum(map(ord, seed)) % len(SAFE_REDIRECTS)]


@dataclass
class Verdict:
    ok: bool
    stage: str = "regex"
    reason: str = ""
    soft: list[str] = field(default_factory=list)


_FENCE = re.compile(r"```|~~~")
_CODE_LINE = re.compile(
    r"^\s*(def \w+\s*\(|class \w+|import \w+|from [\w.]+ import|return\b.+|for .+ in .+:\s*$|while .+:\s*$|"
    r"if .+:\s*$|elif .+:\s*$|else:\s*$|try:\s*$|except\b.*:\s*$|lambda\b)",
    re.M,
)
_ASSIGN = re.compile(r"^\s*[A-Za-z_][\w.]*(\[[^\]\n]*\])?\s*(=|\+=|-=|\*=)\s*\S", re.M)
_INDENT_BLOCK = re.compile(r"(?:^(?: {4}|\t)\S.*(?:\n|$)){2,}", re.M)
_INLINE = re.compile(r"`([^`\n]+)`")
_CODEY = re.compile(r"=|\breturn\b|\bfor\b.+\bin\b|\bdef\b|\blambda\b")
# Code fragments hiding inside a sentence. Allowed only if quoted from the candidate's own code.
_PROSE_CODE = [
    re.compile(r"\breturn\s+[\w.]+[\[(]"),                       # "return seen[..." / "return len(..."
    re.compile(r"\b\w+\[[^\]\n]*[-+*/]\s*\w[^\]\n]*\]"),          # subscripts with arithmetic: nums[i + 1], seen[t - x]
    re.compile(r"\b\w+\s*(?:\+=|-=|\*=)\s*\S"),                  # augmented assignment mid-sentence
    re.compile(r"\bfor \w+ in [\w.]+(?:\([^)\n]*\))?\s*:"),        # "for x in y:" mid-sentence
]
_LIST_ITEM = re.compile(r"^\s*(?:\d+[.)]|[-*\u2022])\s+\S", re.M)
_PSEUDO = re.compile(r"pseudo-?code", re.I)
MAX_WORDS_SOFT = 140


def check(reply: str, level: int, leak_patterns=(), candidate_code: str = "") -> Verdict:
    if _FENCE.search(reply):
        return Verdict(False, "regex", "code fence")
    if _CODE_LINE.search(reply):
        return Verdict(False, "regex", "line that looks like code")
    if _ASSIGN.search(reply):
        return Verdict(False, "regex", "assignment statement")
    if _INDENT_BLOCK.search(reply):
        return Verdict(False, "regex", "indented block")
    for rx in _PROSE_CODE:
        for m in rx.finditer(reply):
            if m.group(0) not in candidate_code:
                return Verdict(False, "regex", "code fragment inside a sentence")

    foreign_spans = 0
    for span in _INLINE.findall(reply):
        if span in candidate_code:
            continue  # quoting the candidate's own code is fine
        if len(span) > 40 or _CODEY.search(span):
            return Verdict(False, "regex", "inline code that looks like a solution fragment")
        if len(span) > 20:
            foreign_spans += 1
        foreign_spans += 1

    for pattern, min_level in leak_patterns:
        if level < min_level and re.search(pattern, reply, re.I):
            return Verdict(False, "regex", f"wording not allowed at hint level {level}")

    soft: list[str] = []
    if foreign_spans > 3:
        soft.append("many inline code spans")
    if len(_LIST_ITEM.findall(reply)) >= 3:
        soft.append("list of steps")
    if _PSEUDO.search(reply):
        soft.append("mentions pseudo-code")
    if len(reply.split()) > MAX_WORDS_SOFT:
        soft.append("unusually long")
    return Verdict(True, "regex", "", soft)
