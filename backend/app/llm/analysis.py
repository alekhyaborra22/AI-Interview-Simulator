"""Pure helpers that turn raw session data into facts for the interviewer.

Nothing here executes candidate code. ast.parse only builds a syntax tree.
"""
import ast
import difflib

FUNC_NODES = (ast.FunctionDef, ast.AsyncFunctionDef)
LOOP_NODES = (ast.For, ast.AsyncFor, ast.While)
COMP_NODES = (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)
HASH_CALLS = {"dict", "set", "frozenset", "defaultdict", "Counter", "OrderedDict"}
SCAN_CALLS = {"index", "count", "remove", "insert", "sum", "min", "max", "sorted", "sort"}

MAX_DIFFS = 3
MAX_DIFF_LINES = 30


def _norm(code: str) -> str:
    return "\n".join(line.rstrip() for line in code.strip().splitlines())


def is_starter(code: str, starter: str) -> bool:
    return _norm(code) == _norm(starter)


# ---------- snapshots and diffs ----------

def with_baseline(rows: list[dict], starter: str, started_at: float, limit: int) -> list[dict]:
    """rows = newest `limit` snapshots, oldest first. Prepend the starter code as the
    baseline when we hold the session's whole history, so the first edit has a diff."""
    if len(rows) < limit:
        return [{"code": starter, "created_at": started_at, "baseline": True}] + rows
    return rows


def recent_diffs(snaps: list[dict], now: float) -> list[dict]:
    out = []
    for old, new in zip(snaps, snaps[1:]):
        if old["code"] == new["code"]:
            continue
        lines = list(difflib.unified_diff(
            old["code"].splitlines(), new["code"].splitlines(), lineterm="", n=1))
        body = [ln for ln in lines if not ln.startswith(("---", "+++"))]
        if len(body) > MAX_DIFF_LINES:
            body = body[:MAX_DIFF_LINES] + ["... (diff truncated)"]
        out.append({"age_s": max(0, int(now - new["created_at"])), "diff": "\n".join(body)})
    return out[-MAX_DIFFS:]


def idle_seconds(snaps: list[dict], now: float, started_at: float) -> int:
    edits = [s for s in snaps if not s.get("baseline")]
    return max(0, int(now - (edits[-1]["created_at"] if edits else started_at)))


def describe_activity(snaps: list[dict], now: float, started_at: float) -> str:
    edits = [s for s in snaps if not s.get("baseline")]
    recent = sum(1 for s in edits if s["created_at"] >= now - 300)
    if edits:
        idle = max(0, int(now - edits[-1]["created_at"]))
        return f"The candidate last changed their code {idle} seconds ago ({recent} edit(s) in the last 5 minutes)."
    return f"The candidate has not edited the code at all yet ({max(0, int(now - started_at))} seconds since the interview began)."


def describe_time(elapsed_s: int, duration_s: int) -> str:
    used, total = elapsed_s // 60, duration_s // 60
    if elapsed_s >= duration_s:
        return f"Time is up: {used} of {total} minutes used (over by {(elapsed_s - duration_s) // 60} min)."
    return f"{used} of {total} minutes used, {(duration_s - elapsed_s) // 60} minutes left."


# ---------- static facts ----------

def _loop_depth(node: ast.AST, d: int = 0) -> int:
    best = d
    for child in ast.iter_child_nodes(node):
        if isinstance(child, LOOP_NODES):
            best = max(best, _loop_depth(child, d + 1))
        elif isinstance(child, COMP_NODES):
            best = max(best, _loop_depth(child, d + len(child.generators)))
        else:
            best = max(best, _loop_depth(child, d))
    return best


def _call_name(call: ast.Call) -> str | None:
    f = call.func
    if isinstance(f, ast.Name):
        return f.id
    if isinstance(f, ast.Attribute):
        return f.attr
    return None


def _walk_scans(node: ast.AST, in_loop: bool, found: set[str]) -> None:
    if isinstance(node, ast.Call) and in_loop:
        name = _call_name(node)
        if name in SCAN_CALLS:
            found.add(name)
    if isinstance(node, (ast.For, ast.AsyncFor)):
        _walk_scans(node.iter, in_loop, found)  # evaluated once
        for n in node.body + node.orelse:
            _walk_scans(n, True, found)
    elif isinstance(node, ast.While):
        for n in [node.test] + node.body + node.orelse:
            _walk_scans(n, True, found)
    elif isinstance(node, COMP_NODES):
        first = node.generators[0]
        for child in ast.iter_child_nodes(node):
            if child is first:
                for sub in ast.iter_child_nodes(child):
                    _walk_scans(sub, in_loop if sub is first.iter else True, found)
            else:
                _walk_scans(child, True, found)
    else:
        for child in ast.iter_child_nodes(node):
            _walk_scans(child, in_loop, found)


def _has_recursion(tree: ast.AST) -> bool:
    for fn in ast.walk(tree):
        if not isinstance(fn, FUNC_NODES):
            continue
        for n in ast.walk(fn):
            if not isinstance(n, ast.Call):
                continue
            f = n.func
            if isinstance(f, ast.Name) and f.id == fn.name:
                return True
            if isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name) \
                    and f.value.id in ("self", "cls") and f.attr == fn.name:
                return True
    return False


def _all_stubs(tree: ast.AST) -> bool:
    funcs = [n for n in ast.walk(tree) if isinstance(n, FUNC_NODES)]
    if not funcs:
        return not getattr(tree, "body", [])
    for fn in funcs:
        for stmt in fn.body:
            if isinstance(stmt, ast.Pass):
                continue
            if isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Constant):
                continue
            return False
    return True


def code_facts(code: str) -> dict:
    try:
        tree = ast.parse(code)
    except SyntaxError as e:
        return {"syntax_ok": False, "syntax_error": f"line {e.lineno}: {e.msg}"}
    except (ValueError, RecursionError, MemoryError):
        return {"syntax_ok": None}
    try:
        hash_used = any(isinstance(n, (ast.Dict, ast.Set, ast.DictComp, ast.SetComp)) for n in ast.walk(tree)) or \
            any(isinstance(n, ast.Call) and _call_name(n) in HASH_CALLS for n in ast.walk(tree))
        sorting = any(isinstance(n, ast.Call) and _call_name(n) in ("sorted", "sort") for n in ast.walk(tree))
        scans: set[str] = set()
        _walk_scans(tree, False, scans)
        return {
            "syntax_ok": True,
            "stub_only": _all_stubs(tree),
            "max_loop_depth": _loop_depth(tree),
            "hash_container": hash_used,
            "sorting": sorting,
            "recursion": _has_recursion(tree),
            "scans_in_loop": sorted(scans),
        }
    except RecursionError:
        return {"syntax_ok": None}


def format_facts(f: dict) -> str:
    if f.get("syntax_ok") is None:
        return "Static analysis was not possible for this code."
    if f["syntax_ok"] is False:
        return f"Syntax: INVALID ({f['syntax_error']}). The candidate may simply be mid-typing; do not nag about it."
    if f["stub_only"]:
        return "The functions contain no real logic yet (only pass or docstrings)."
    lines = [
        "Syntax: valid",
        f"Maximum loop nesting depth: {f['max_loop_depth']}",
        f"Uses a dict or set: {'yes' if f['hash_container'] else 'no'}",
        f"Uses sorting: {'yes' if f['sorting'] else 'no'}",
        f"Uses recursion: {'yes' if f['recursion'] else 'no'}",
    ]
    if f["scans_in_loop"]:
        lines.append("Calls inside loops that may hide linear work: " + ", ".join(f["scans_in_loop"]))
    return "\n".join(lines)
