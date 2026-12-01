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
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import compile_policy  # noqa: E402
from pathmatch import matches  # noqa: E402

GOVERNANCE = (".algol/policy.toml", ".algol/compiled/**")
# Files an agent must not edit with its tools: the record and decision log hold
# decisions, and allowed_signers says whose decisions count.
DECISION_FILES = (".algol/record.json", ".algol/events.jsonl", ".algol/allowed_signers")
# Of those, the files the Bash sandbox also denies. The record is left out there
# because the gate itself writes it when it runs inside the sandbox.
SANDBOX_DECISION_FILES = (".algol/events.jsonl", ".algol/allowed_signers")
_WILD = set("*?[")


def edit_rule(glob: str) -> str:
    """An anchored Claude Code Edit rule for a repo-relative Algol glob."""
    return f"Edit(/{glob.lstrip('/')})"


def sandbox_prefix(glob: str) -> str | None:
    """The literal path a glob covers exactly, for sandbox.filesystem.denyWrite:
    a plain file path, or a directory followed only by `/**`. Anything else (a
    wildcard before the first separator, or one inside a later part such as
    `src/auth*/**`) returns None, because its literal prefix would deny far more
    than the glob means."""
    parts = glob.strip("/").split("/")
    literal = []
    for part in parts:
        if any(c in _WILD for c in part):
            break
        literal.append(part)
    if not literal:
        return None
    rest = parts[len(literal):]
    if rest in ([], ["**"]):
        return "/".join(literal)
    return None


_SKIP_DIRS = {".git", "node_modules", ".venv", "venv", "__pycache__"}
_MAX_WALK = 50_000


class WalkCapped(Exception):
    """The repository has more entries than the walk will read."""


def existing_matches(glob: str, root: Path) -> list[str]:
    """Existing paths under root that a wildcard glob covers: directories for a
    glob ending in /** and files otherwise. Used to write sandbox paths for globs
    that have no literal prefix; paths created later are not covered. Skipped
    directories are pruned before counting; raises WalkCapped past the cap so a
    large tree never yields a silently empty answer."""
    out, seen = [], 0
    want_dir = glob.endswith("/**")
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in _SKIP_DIRS)
        base = Path(dirpath)
        for name in dirnames + sorted(filenames):
            seen += 1
            if seen > _MAX_WALK:
                raise WalkCapped(f"more than {_MAX_WALK} entries under {root}")
            path = base / name
            rel = path.relative_to(root).as_posix()
            if want_dir and name in dirnames and matches(glob, rel + "/_"):
                if not any(rel.startswith(o + "/") for o in out):
                    out.append(rel)
            elif not want_dir and name in filenames and matches(glob, rel):
                out.append(rel)
    return sorted(out)


def build(routing: dict, root: Path, mode: str = "ask", sandbox: bool = False) -> tuple[dict, list[str]]:
    """Settings JSON for the policy, plus the globs a sandbox path cannot express
    fully (their existing matches are listed; future ones are not)."""
    undo = [g for u in routing.get("undo_cost", []) for g in u.get("paths", [])]
    rules = sorted({edit_rule(g) for g in undo})
    settings: dict = {"permissions": {"deny": sorted({edit_rule(g) for g in GOVERNANCE + DECISION_FILES})}}
    settings["permissions"][mode] = sorted(set(settings["permissions"].get(mode, [])) | set(rules))
    unexpressed: list[str] = []
    if sandbox:
        paths = set()
        for g in list(undo) + list(GOVERNANCE) + list(SANDBOX_DECISION_FILES):
            prefix = sandbox_prefix(g)
            if prefix is not None:
                paths.add(str((root / prefix).resolve()))
                continue
            paths.update(str((root / f).resolve()) for f in existing_matches(g, root))
            unexpressed.append(g)
        # allowUnsandboxedCommands false: the model cannot ask to run a command
        # outside the sandbox, which would step around every denyWrite path.
        settings["sandbox"] = {"enabled": True, "allowUnsandboxedCommands": False,
                               "filesystem": {"denyWrite": sorted(paths)}}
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
        sb["allowUnsandboxedCommands"] = False
        fs = sb.setdefault("filesystem", {})
        fs["denyWrite"] = sorted(set(fs.get("denyWrite", [])) | set(new["sandbox"]["filesystem"]["denyWrite"]))
    return out


def _load(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    except json.JSONDecodeError:
        return {"__invalid__": str(path)}


def audit(expected: dict, files: list[Path]) -> list[tuple[str, str]]:
    """Compare the Claude Code settings in `files` (merged as Claude Code merges
    them: lists combined, later scalars win) with what the policy needs. Returns
    (slug, gap) pairs; empty means the harness enforces what the policy asks."""
    loaded = [_load(f) for f in files]
    gaps: list[tuple[str, str]] = []
    for f, d in zip(files, loaded):
        if "__invalid__" in d:
            gaps.append(("invalid-settings", f"{f} is not valid JSON, so Claude Code may ignore it"))
    have: set[str] = set()
    sandbox: dict = {}
    mode = None
    mcp: list[str] = []
    for d in loaded:
        perms = d.get("permissions", {}) if isinstance(d.get("permissions"), dict) else {}
        for key in ("deny", "ask"):
            have.update(perms.get(key, []) or [])
        mode = perms.get("defaultMode", mode)
        if isinstance(d.get("sandbox"), dict):
            sandbox = {**sandbox, **d["sandbox"]}
        mcp += list((d.get("mcpServers") or {}).keys()) + list(d.get("enabledMcpjsonServers") or [])
    for rule in sorted(set(expected["permissions"].get("deny", []))):
        if rule not in have:
            gaps.append((f"missing-deny", f"no deny rule {rule}"))
    for key in ("ask", "deny"):
        for rule in sorted(set(expected["permissions"].get(key, [])) - set(expected["permissions"].get("deny", []))):
            if rule not in have:
                gaps.append(("missing-rule", f"no ask or deny rule {rule}"))
    if not sandbox.get("enabled"):
        gaps.append(("sandbox-off", "the Bash sandbox is not enabled, so scripts can write any path the user can"))
    elif sandbox.get("allowUnsandboxedCommands", True) is not False:
        gaps.append(("unsandboxed-allowed", "allowUnsandboxedCommands is not false, so a command can ask to run "
                     "outside the sandbox"))
    if mode == "bypassPermissions":
        gaps.append(("bypass-mode", "permissions.defaultMode is bypassPermissions, which turns every rule off"))
    for name in sorted(set(mcp)):
        gaps.append((f"mcp-{name}", f"MCP server {name} is enabled; confirm it should reach this repository"))
    return gaps


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="generate Claude Code permission rules from an Algol policy.")
    parser.add_argument("--policy", type=Path, default=Path(".algol/policy.toml"), help="the Algol policy")
    parser.add_argument("--root", type=Path, default=None, help="project root (default: two levels up from the policy)")
    parser.add_argument("--mode", choices=("ask", "deny"), default="ask",
                        help="what Claude Code does on an agent edit to an undo-cost path (default: ask)")
    parser.add_argument("--sandbox", action="store_true",
                        help="also enable the Bash sandbox and deny writes to the paths it can express")
    parser.add_argument("--audit", action="store_true",
                        help="compare the project's Claude Code settings (and --user-settings) with what the "
                             "policy needs; exit 3 on any gap")
    parser.add_argument("--user-settings", type=Path, default=None,
                        help="with --audit, also read this user settings file (for example ~/.claude/settings.json)")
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
    try:
        settings, unexpressed = build(routing, root, args.mode, args.sandbox or args.audit)
    except WalkCapped as exc:
        print(f"permissions: {exc}; sandbox paths for wildcard globs were not computed. Narrow the policy's "
              "globs or rerun without --sandbox", file=sys.stderr)
        return 1
    if args.audit:
        files = [root / ".claude" / "settings.json", root / ".claude" / "settings.local.json"]
        if args.user_settings is not None:
            files.insert(0, args.user_settings)
        gaps = audit(settings, files)
        for _, gap in gaps:
            print(f"permissions: audit: {gap}", file=sys.stderr)
        if gaps:
            print(f"permissions: audit: {len(gaps)} gap(s); the harness does not enforce what the policy asks",
                  file=sys.stderr)
            return 3
        print("permissions: audit: the settings enforce what the policy asks", file=sys.stderr)
        return 0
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
