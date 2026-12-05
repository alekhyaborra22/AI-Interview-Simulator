# `reference_notes` is server-only. It is NEVER sent to the client.
# Phase (e) uses it to help the judge recognise solution leakage.

PROBLEMS = {
    "two-sum": {
        "id": "two-sum",
        "title": "Two Sum",
        "difficulty": "Easy",
        "statement": (
            "Given a list of integers `nums` and an integer `target`, return the "
            "indices of the two numbers that add up to `target`. Each input has "
            "exactly one solution, and you may not use the same element twice."
        ),
        "starter_code": "def two_sum(nums, target):\n    pass\n",
        "reference_notes": (
            "Optimal: one pass with a hash map from value to index (look up "
            "target - x). O(n) time, O(n) space. Brute force is O(n^2) time, "
            "O(1) space. Sorting plus two pointers loses the original indices."
        ),
        "optimal": {"time": "O(n)", "space": "O(n)"},
        # (regex, minimum hint level at which this wording is allowed). 5 = never.
        "leak_patterns": [
            (r"hash\s?-?(map|table|set)\b|\bdictionary\b|\bdict\b|\bhashing\b", 3),
            (r"complement|target\s*[-\u2212\u2013]\s*\w+|\b(one|single) (pass|loop)\b", 5),
        ],
    },
    "valid-parentheses": {
        "id": "valid-parentheses",
        "title": "Valid Parentheses",
        "difficulty": "Easy",
        "statement": (
            "Given a string `s` containing only the characters ()[]{}, decide "
            "whether it is valid. Brackets must close in the correct order and "
            "every closing bracket must match the most recent unclosed opener."
        ),
        "starter_code": "def is_valid(s):\n    pass\n",
        "reference_notes": (
            "Optimal: a stack of opening brackets plus a map from closer to "
            "opener. Valid only if the stack is empty at the end. O(n) time, "
            "O(n) space."
        ),
        "optimal": {"time": "O(n)", "space": "O(n)"},
        "leak_patterns": [
            (r"\bstack\b|\blifo\b|last[- ]in,? first[- ]out", 3),
            (r"\b(push|pop)\b|\bappend\b", 5),
        ],
    },
    "lru-cache": {
        "id": "lru-cache",
        "title": "LRU Cache",
        "difficulty": "Medium",
        "statement": (
            "Design a cache with a fixed `capacity` supporting `get(key)` and "
            "`put(key, value)`, both in O(1) average time. When capacity is "
            "exceeded, evict the least recently used key. `get` on a missing "
            "key returns -1."
        ),
        "starter_code": (
            "class LRUCache:\n"
            "    def __init__(self, capacity):\n"
            "        pass\n\n"
            "    def get(self, key):\n"
            "        pass\n\n"
            "    def put(self, key, value):\n"
            "        pass\n"
        ),
        "reference_notes": (
            "Optimal: hash map plus doubly linked list (move-to-front on use, "
            "evict from the tail). OrderedDict is an acceptable shortcut. "
            "O(1) get/put, O(capacity) space."
        ),
        "optimal": {"time": "O(1) per operation", "space": "O(capacity)"},
        "leak_patterns": [
            (r"hash\s?-?(map|table)|\bdictionary\b|\bdict\b|linked list", 3),
            (r"ordereddict|move_to_end|popitem|\bdeque\b|\bsentinel\b|dummy (head|node)|head and tail", 5),
        ],
    },
}

PUBLIC_FIELDS = ("id", "title", "difficulty", "statement", "starter_code")


def public_problem(p: dict) -> dict:
    return {k: p[k] for k in PUBLIC_FIELDS}
