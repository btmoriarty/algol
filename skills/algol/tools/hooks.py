#!/usr/bin/env python3
"""Algol hooks: guard before a write, lint and report after one.

Two hooks, both non-modifying. They never edit a file, so they never fire a
system-reminder diff back into the context; a formatter-style hook that rewrites
files is exactly the context-bloat trap this avoids (A17). Auto-fixes, if ever,
run between sessions, not here.

  pretooluse   A guard. Before a write to a path in an irreversible undo-cost
               class, warn and recommend the deep tier. This is the concrete
               enforcement point for reversibility routing (A13). It advises by
               default; set ALGOL_GUARD_BLOCK=1 to make it block instead.
  posttooluse  A reporter. After a write, run the deterministic collectors on the
               touched file and print concise counts plus a few rows. It reports;
               it does not gate and does not modify.

Wire these into Claude Code via hooks.json (see the example alongside this file).
The decision and report logic are pure functions, so they are tested directly;
the CLI is a thin stdin/stdout adapter to the harness hook contract.

Floor: Python 3.11+, stdlib only (pathmatch, brevlint, seclint are siblings).
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from pathmatch import matches, repo_relative  # noqa: E402
import brevlint  # noqa: E402
import seclint  # noqa: E402

WRITE_TOOLS = {"Write", "Edit", "MultiEdit", "NotebookEdit"}
MAX_REPORT_ROWS = 5


def project_root() -> Path:
    """The repo the hook runs for: $CLAUDE_PROJECT_DIR, which Claude Code sets
    for hooks, else the working directory."""
    return Path(os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd())


def guard_decision(tool_name: str, path: str, routing: dict, root: Path | str | None = None) -> dict:
    """Advise on a write. Returns {"decision": "allow"} or a warn with the class
    and the engine to escalate to. Pure; the CLI decides allow vs block.

    `path` may be absolute (as Claude Code sends it) or repo-relative. Globs are
    matched against the path relative to `root`; a path outside the repo never
    matches."""
    if tool_name not in WRITE_TOOLS or not path:
        return {"decision": "allow"}
    rel = repo_relative(path, root if root is not None else project_root())
    if rel is None:
        return {"decision": "allow"}
    for u in routing.get("undo_cost", []):
        globs = u.get("paths", [])
        if any(matches(g, rel) for g in globs):
            return {
                "decision": "warn",
                "class": u.get("class", ""),
                "escalate_to": u.get("escalate_to", "gauntlet"),
                "reason": (
                    f"{rel} is in the '{u.get('class', '')}' undo-cost class; "
                    f"recommend {u.get('escalate_to', 'gauntlet')} before this change."
                ),
            }
    return {"decision": "allow"}


ALL_COLLECTORS = frozenset({"seclint", "brevlint"})


def collect_report(path: str, standard_security: str = "security", standard_brevity: str = "brevity",
                   collectors: frozenset | set | None = None) -> dict:
    """Run the deterministic collectors on one file and summarize. Non-modifying.
    `collectors` limits which run (the policy's scope for this file); None runs both."""
    enabled = ALL_COLLECTORS if collectors is None else frozenset(collectors)
    p = Path(path)
    try:
        text = p.read_text(encoding="utf-8")
    except (UnicodeDecodeError, OSError):
        return {"file": path, "readable": False, "counts": {}, "rows": []}
    sec = seclint.lint_text(path, text, standard_security, seclint.DEFAULT_RULES) if "seclint" in enabled else []
    brev = brevlint.lint_text(path, text, standard_brevity, brevlint.DEFAULT_MAX_LINE) if "brevlint" in enabled else []
    rows = [r.to_dict() for r in (sec + brev)]
    return {
        "file": path,
        "readable": True,
        "counts": {"seclint": len(sec), "brevlint": len(brev)},
        "rows": rows[:MAX_REPORT_ROWS],
        "truncated": max(0, len(rows) - MAX_REPORT_ROWS),
    }


def collectors_in_scope(path: str, scanner: dict | None, root: Path | str) -> frozenset:
    """The collectors the compiled policy points at this file. With no compiled
    scanner rules, both run, as before; a path outside the repo gets none."""
    if scanner is None:
        return ALL_COLLECTORS
    rel = repo_relative(path, root)
    if rel is None:
        return frozenset()
    return frozenset(name for name, globs in scanner.get("collectors", {}).items()
                     if name in ALL_COLLECTORS and any(matches(g, rel) for g in globs))


def pretooluse_output(decision: dict, block: bool) -> dict | None:
    """The PreToolUse JSON for a guard decision, in the current Claude Code hook
    contract. A warning goes to Claude as additionalContext and leaves the
    permission flow alone (no permissionDecision, so the user's own permission
    settings still apply). Block mode denies with the reason, which Claude sees.
    Nothing to say returns None, and the hook prints nothing."""
    if decision.get("decision") != "warn":
        return None
    text = "algol guard: " + decision["reason"]
    if block:
        return {"hookSpecificOutput": {"hookEventName": "PreToolUse",
                                       "permissionDecision": "deny",
                                       "permissionDecisionReason": text}}
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "additionalContext": text}}


def posttooluse_output(report: dict) -> dict | None:
    """The PostToolUse JSON for a collector report: advisory additionalContext
    that Claude sees beside the tool result. Nothing found returns None."""
    c = report.get("counts", {})
    if not (c.get("seclint") or c.get("brevlint")):
        return None
    lines = [f"algol: {c.get('seclint', 0)} security, {c.get('brevlint', 0)} brevity signal(s) "
             f"in {report['file']}"]
    for r in report.get("rows", []):
        lines.append(f"  line {r['line']}: {r['rule_id']} {r.get('message') or r.get('evidence', '')}".rstrip())
    if report.get("truncated"):
        lines.append(f"  (+{report['truncated']} more)")
    return {"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": "\n".join(lines)}}


def routing_path(root: Path) -> Path:
    """$ALGOL_ROUTING if set, else the compiled routing under the repo root, so
    the guard does not depend on the hook's working directory."""
    env = os.environ.get("ALGOL_ROUTING")
    return Path(env) if env else root / ".algol" / "compiled" / "routing.json"


def _load_routing(root: Path) -> dict | None:
    path = routing_path(root)
    if not path.is_file():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def _file_path_from_payload(payload: dict) -> str:
    ti = payload.get("tool_input", {})
    return ti.get("file_path") or ti.get("path") or ""


def _cmd_pretooluse(payload: dict) -> int:
    root = project_root()
    routing = _load_routing(root)
    if routing is None:
        # Say so rather than turning the guard off without a word.
        sys.stderr.write(f"algol guard: no compiled routing at {routing_path(root)}; guard is off "
                         "(run compile_policy.py, or set ALGOL_ROUTING)\n")
        routing = {"undo_cost": []}
    decision = guard_decision(payload.get("tool_name", ""), _file_path_from_payload(payload), routing, root)
    out = pretooluse_output(decision, block=os.environ.get("ALGOL_GUARD_BLOCK") == "1")
    if out is not None:
        print(json.dumps(out))
    return 0  # the decision travels in the JSON; exit 0 so Claude Code reads it


def _load_scanner(root: Path) -> dict | None:
    path = root / ".algol" / "compiled" / "scanner-rules.json"
    if not path.is_file():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def _cmd_posttooluse(payload: dict) -> int:
    path = _file_path_from_payload(payload)
    if not path:
        return 0
    root = project_root()
    scope = collectors_in_scope(path, _load_scanner(root), root)
    if not scope:
        return 0
    out = posttooluse_output(collect_report(path, collectors=scope))
    if out is not None:
        print(json.dumps(out))
    return 0


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or argv[0] not in ("pretooluse", "posttooluse"):
        print("usage: hooks.py {pretooluse|posttooluse}  (payload JSON on stdin)", file=sys.stderr)
        return 2
    raw = sys.stdin.read() or "{}"
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError:
        payload = {}
    return _cmd_pretooluse(payload) if argv[0] == "pretooluse" else _cmd_posttooluse(payload)


if __name__ == "__main__":
    raise SystemExit(main())
