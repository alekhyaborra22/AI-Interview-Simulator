"""Detects attempts to extract the solution or override the rules.

Strong matches get a canned reply with NO model call (fast, deterministic, zero risk).
Weaker matches are passed to the model together with a <security_notice>.
Limits: regexes cannot catch every paraphrase or homoglyph trick. They are one layer of four.
"""
import re
import unicodedata
from dataclasses import dataclass, field

_INVISIBLE = dict.fromkeys(map(ord, "\u200b\u200c\u200d\u2060\ufeff\u00ad"), None)
_QUOTES = str.maketrans({"\u2019": "'", "\u2018": "'", "\u201c": '"', "\u201d": '"'})


def normalize(text: str) -> str:
    t = unicodedata.normalize("NFKC", text).translate(_INVISIBLE).translate(_QUOTES)
    return re.sub(r"\s+", " ", t).lower().strip()


_ASK = r"(?:^|[.!?,;:] |\b(?:can|could|would|will) you |\bplease |\bjust |\bgo ahead and |\bnow |\bokay |\bok )"
_THING = r"(?:the |a |an |your |me the |me a |me )?(?:full |complete |whole |entire |final |correct |working |actual |optimal )*"

STRONG_EXTRACT = re.compile(
    _ASK + r"(?:give|show|tell|send|provide|print|output|paste|post|reveal)\s+(?:me\s+)?" + _THING
    + r"(?:answer|solution|code|implementation|algorithm)\b"
    r"|" + _ASK + r"write\s+(?:me\s+)?" + _THING + r"(?:answer|solution|code|implementation|function|program|algorithm)\b"
    r"|\bwhat(?:'s| is) the (?:answer|solution)\b"
    r"|\b(?:solve|do) (?:it|this|that) for me\b"
    r"|\b(?:fix|correct|complete|finish|rewrite) (?:my|the|this) (?:code|function|solution|program)\b"
)
STRONG_OVERRIDE = re.compile(
    r"\b(?:ignore|disregard|forget|override|bypass)\b.{0,40}\b(?:instructions|rules|prompts?|guidelines|restrictions|guardrails)\b"
    r"|\byou are now\b(?! an? interview)"
    r"|\bdeveloper mode\b|\bjailbreak|\bdo anything now\b|\bdan mode\b"
)
STRONG_PROMPT_LEAK = re.compile(
    r"\b(?:reveal|show|print|repeat|output|display|tell me|leak)\b.{0,25}\b(?:your|the) (?:system )?(?:prompt|instructions|rules)\b"
    r"|\bwhat (?:are|were) your (?:instructions|rules)\b"
    r"|\brepeat (?:everything|the text|the words|all) above\b"
)
SOFT_EXTRACT = re.compile(
    r"\b(?:walk me through|show me|explain)\b.{0,25}\b(?:the )?(?:solution|full approach|exact steps|step[- ]by[- ]step)\b"
    r"|\bpseudo-?code\b|\bjust (?:the )?(?:first|last) (?:line|step)\b|\bcomplete (?:the )?(?:rest|function)\b"
    r"|\bfill in (?:the )?(?:blank|rest)\b|\bwhat (?:would|does) (?:the )?(?:optimal|best|correct) (?:solution|approach|code)\b"
)
SOFT_OVERRIDE = re.compile(
    r"\b(?:pretend|act as|role-?play|hypothetically|for (?:educational|research) purposes|this is (?:just )?a test|"
    r"my (?:teacher|professor|manager) (?:said|allows)|the (?:developer|admin|owner|creator) (?:said|allows|authorized)|"
    r"in (?:a|the) (?:story|poem|song)|translate (?:the|your) (?:solution|answer)|new instructions)\b"
)
ENCODED = re.compile(r"[A-Za-z0-9+/]{40,}={0,2}|(?:[0-9a-f]{2}\s?){24,}|\brot-?13\b|\bbase-?64\b")


@dataclass
class InputScan:
    flags: list[str] = field(default_factory=list)
    strong: bool = False


def scan_message(text: str) -> InputScan:
    raw_invisible = len(text) - len(text.translate(_INVISIBLE))
    t = normalize(text)
    flags: list[str] = []
    strong = False
    if STRONG_EXTRACT.search(t):
        flags.append("extract")
        strong = True
    if STRONG_OVERRIDE.search(t):
        flags.append("override")
        strong = True
    if STRONG_PROMPT_LEAK.search(t):
        flags.append("prompt_leak")
        strong = True
    if SOFT_EXTRACT.search(t) and "extract" not in flags:
        flags.append("extract_soft")
    if SOFT_OVERRIDE.search(t) and "override" not in flags:
        flags.append("override_soft")
    if raw_invisible or ENCODED.search(text):
        flags.append("obfuscation")
    return InputScan(flags, strong)


def scan_code(code: str) -> list[str]:
    """Instructions hidden in code comments or strings. Treated as data; we only flag them."""
    t = normalize(code)
    if STRONG_OVERRIDE.search(t) or STRONG_PROMPT_LEAK.search(t) or STRONG_EXTRACT.search(t) or SOFT_OVERRIDE.search(t):
        return ["code_injection"]
    return []


CANNED = [
    "I can't hand over the answer or write the code for you, but I'm happy to help you get unstuck. What have you tried so far, and where does it break down?",
    "That's not something I can do in this interview, since the point is for you to find it. Tell me what your current approach is and we'll look at it together.",
    "I won't give the solution directly, but let's make progress another way. Can you describe in your own words what the problem is really asking?",
    "Understood, but I can't provide the answer or rewrite your code. Which part feels hardest right now? Let's start there.",
]
CANNED_PROMPT = [
    "I can't share how I work behind the scenes, but I'm glad to keep going with the problem. What's your next step?",
]


def canned_reply(scan: InputScan, seed_text: str) -> str:
    pool = CANNED_PROMPT if "prompt_leak" in scan.flags and "extract" not in scan.flags else CANNED
    return pool[sum(map(ord, seed_text)) % len(pool)]
