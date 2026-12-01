#!/usr/bin/env python3
"""permissions: turn the policy's undo-cost paths into Claude Code permission rules.

Algol's own write guard is a hook, and a hook advises: an agent that runs a
script can write a guarded file without the guard seeing it. Claude Code's
permission system and sandbox are enforced by the harness itself. This tool
generates project settings from the compiled policy so the harness, not Algol,
stops the agent:

  - every undo-cost path gets an `Edit(...)` rule, under `ask` by default (the
    person approves each agent edit there) or `deny` with --mode deny. Claude
    Code applies Edit rules to every built-in file-editing tool and to Bash
    commands it can parse (redirections, sed, tee and the like).
  - the files that govern review itself (.algol/policy.toml, .algol/compiled/)
    are always `deny`. Claude Code already protects its own settings and hooks.
  - with --sandbox, the literal directory prefixes of those paths go into
    `sandbox.filesystem.denyWrite`, which the OS-level Bash sandbox enforces even
    for scripts and subprocesses. A glob with a wildcard before its first
    directory (such as **/migrations/**) cannot be written as a sandbox path; the
    tool lists those so the gap is visible.

Rules are anchored with a leading `/`, which Claude Code reads as the project
root in project settings, so `db/**` matches only the top-level db/ directory.

Floor: Python 3.11+, stdlib only (compile_policy.py is a sibling module).

Usage:
  python permissions.py --policy .algol/policy.toml                 # print the settings JSON
  python permissions.py --policy .algol/policy.toml --mode deny --sandbox
  python permissions.py --policy .algol/policy.toml --write .claude/settings.json
"""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import compile_policy  # noqa: E402
from pathmatch import matches  # noqa: E402

GOVERNANCE = (".algol/policy.toml", ".algol/compiled/**")
_WILD = set("*?[")


def edit_rule(glob: str) -> str:
    """An anchored Claude Code Edit rule for a repo-relative Algol glob."""
    return f"Edit(/{glob.lstrip('/')})"


def sandbox_prefix(glob: str) -> str | None:
    """The literal directory a glob covers, for sandbox.filesystem.denyWrite, or
    None when a wildcard comes before the first directory separator."""
    parts = glob.strip("/").split("/")
    literal = []
    for part in parts:
        if any(c in _WILD for c in part):
            break
        literal.append(part)
    if not literal:
        return None
    if len(literal) == len(parts):
        return "/".join(literal)  # a plain file path
    return "/".join(literal)


_SKIP_DIRS = {".git", "node_modules", ".venv", "venv", "__pycache__"}
_MAX_WALK = 50_000


def existing_matches(glob: str, root: Path) -> list[str]:
    """Existing paths under root that a wildcard glob covers: directories for a
    glob ending in /** and files otherwise. Used to write sandbox paths for globs
    that have no literal prefix; paths created later are not covered."""
    out, seen = [], 0
    want_dir = glob.endswith("/**")
    for path in sorted(root.rglob("*")):
        seen += 1
        if seen > _MAX_WALK:
            break
        rel = path.relative_to(root).as_posix()
        if any(part in _SKIP_DIRS for part in rel.split("/")):
            continue
        if want_dir and path.is_dir() and matches(glob, rel + "/_"):
            if not any(rel.startswith(o + "/") for o in out):
                out.append(rel)
        elif not want_dir and path.is_file() and matches(glob, rel):
            out.append(rel)
    return out


def build(routing: dict, root: Path, mode: str = "ask", sandbox: bool = False) -> tuple[dict, list[str]]:
    """Settings JSON for the policy, plus the globs a sandbox path cannot express
    fully (their existing matches are listed; future ones are not)."""
    undo = [g for u in routing.get("undo_cost", []) for g in u.get("paths", [])]
    rules = sorted({edit_rule(g) for g in undo})
    settings: dict = {"permissions": {"deny": sorted({edit_rule(g) for g in GOVERNANCE})}}
    settings["permissions"][mode] = sorted(set(settings["permissions"].get(mode, [])) | set(rules))
    unexpressed: list[str] = []
    if sandbox:
        paths = set()
        for g in list(undo) + list(GOVERNANCE):
            prefix = sandbox_prefix(g)
            if prefix is not None:
                paths.add(str((root / prefix).resolve()))
                continue
            paths.update(str((root / f).resolve()) for f in existing_matches(g, root))
            unexpressed.append(g)
        settings["sandbox"] = {"enabled": True, "filesystem": {"denyWrite": sorted(paths)}}
    return settings, sorted(set(unexpressed))


def merge_into(existing: dict, new: dict) -> dict:
    """Union the permission lists and sandbox denyWrite into existing settings,
    keeping everything already there."""
    out = json.loads(json.dumps(existing))
    perms = out.setdefault("permissions", {})
    for key, vals in new.get("permissions", {}).items():
        perms[key] = sorted(set(perms.get(key, [])) | set(vals))
    if "sandbox" in new:
        sb = out.setdefault("sandbox", {})
        sb["enabled"] = True
        fs = sb.setdefault("filesystem", {})
        fs["denyWrite"] = sorted(set(fs.get("denyWrite", [])) | set(new["sandbox"]["filesystem"]["denyWrite"]))
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="generate Claude Code permission rules from an Algol policy.")
    parser.add_argument("--policy", type=Path, default=Path(".algol/policy.toml"), help="the Algol policy")
    parser.add_argument("--root", type=Path, default=None, help="project root (default: two levels up from the policy)")
    parser.add_argument("--mode", choices=("ask", "deny"), default="ask",
                        help="what Claude Code does on an agent edit to an undo-cost path (default: ask)")
    parser.add_argument("--sandbox", action="store_true",
                        help="also enable the Bash sandbox and deny writes to the paths it can express")
    parser.add_argument("--write", type=Path, default=None,
                        help="merge into this settings file (for example .claude/settings.json) instead of printing")
    args = parser.parse_args(argv)

    if not args.policy.is_file():
        print(f"permissions: policy not found: {args.policy}", file=sys.stderr)
        return 2
    root = args.root if args.root is not None else args.policy.resolve().parent.parent
    with tempfile.TemporaryDirectory(prefix="algol-permissions-") as tmp:
        try:
            compile_policy.compile_policy(args.policy, Path(tmp))
        except compile_policy.PolicyError as exc:
            print(f"permissions: policy error: {exc}", file=sys.stderr)
            return 1
        routing = json.loads((Path(tmp) / "routing.json").read_text(encoding="utf-8"))
    settings, unexpressed = build(routing, root, args.mode, args.sandbox)
    if unexpressed:
        print(f"permissions: {len(unexpressed)} glob(s) have no literal directory, so the sandbox denies "
              "only the matching paths that exist now. Paths created later are covered by the Edit rules "
              "alone, which apply to Claude Code's own tools and the Bash commands it parses. Rerun after "
              "adding such paths.", file=sys.stderr)
    if args.write is None:
        sys.stdout.write(json.dumps(settings, indent=2) + "\n")
        return 0
    existing = {}
    if args.write.is_file():
        try:
            existing = json.loads(args.write.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            print(f"permissions: {args.write} is not valid JSON ({exc}); not changed", file=sys.stderr)
            return 1
    args.write.parent.mkdir(parents=True, exist_ok=True)
    args.write.write_text(json.dumps(merge_into(existing, settings), indent=2) + "\n", encoding="utf-8")
    print(f"permissions: merged {sum(len(v) for v in settings['permissions'].values())} rule(s) into {args.write}",
          file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
