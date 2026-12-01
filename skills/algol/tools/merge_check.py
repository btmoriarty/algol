#!/usr/bin/env python3
"""merge_check: confirm that what merged is what the gate reviewed.

The gate writes a manifest for each pinned run (`.algol/runs/manifest-*.json`):
the reviewed commit and tree, the policy hash, and the blob id of every file it
read. A review is only worth something if the bytes that merge are those bytes.
This tool compares a merge commit with a manifest:

  - the files the merge changes (relative to its first parent, or --against)
    must be exactly the files the manifest reviewed, changed or deleted;
  - each changed file's blob in the merge must equal the reviewed blob;
  - each reviewed deletion must be absent from the merge.

Any difference means content merged that the gate did not see, such as a commit
pushed after review, a conflict resolution, or a rebase onto a moved base. It
exits 3 and lists each difference. Run it where the coding agent cannot change
it, after the merge or as a required check on the merge queue.

Floor: Python 3.11+, stdlib only (changed.py is a sibling module).

Usage:
  python merge_check.py --manifest .algol/runs/manifest-....json --commit HEAD
  python merge_check.py --latest --commit origin/main --against <base>
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import changed as changed_mod  # noqa: E402

MISMATCH = 3


def latest_manifest(root: Path) -> Path | None:
    runs = root / ".algol" / "runs"
    found = sorted(runs.glob("manifest-*.json")) if runs.is_dir() else []
    return found[-1] if found else None


def compare(root: Path, manifest: dict, commit: str, against: str | None = None) -> list[str]:
    """Differences between a merge and the reviewed manifest; empty means they match."""
    if not manifest.get("head"):
        return ["the manifest is from an unpinned working-tree run; run the gate with --head or "
                "--staged so the review is bound to fixed objects"]
    verdict = manifest.get("verdict")
    if verdict != "pass":
        return [f"the reviewed run did not pass (verdict: {verdict or 'not recorded'}); a merge can match "
                "only a review that ran with --enforce and passed"]
    against = against or f"{commit}^1"
    proc = subprocess.run(["git", "-C", str(root), "diff", "--name-only", "-z", "--relative", "--no-renames",
                           against, commit], capture_output=True, text=True, errors="surrogateescape")
    if proc.returncode != 0:
        return [f"git diff {against} {commit} failed: {proc.stderr.strip()}"]
    merged = {n for n in proc.stdout.split("\0") if n and not n.startswith(".algol/runs/")
              and n not in (".algol/record.json", ".algol/events.jsonl")}
    reviewed = set(manifest.get("files", {})) | set(manifest.get("deleted", []))
    out = []
    for rel in sorted(merged - reviewed):
        out.append(f"{rel} changed in the merge but was not reviewed")
    for rel in sorted(reviewed - merged):
        out.append(f"{rel} was reviewed but the merge does not change it")
    for rel, blob in sorted(manifest.get("files", {}).items()):
        if rel not in merged:
            continue
        now = changed_mod.blob_at(root, commit, rel)
        if blob is None:
            out.append(f"{rel} could not be read during review, so its merged content was never seen")
        elif now != blob:
            out.append(f"{rel} merged with content the gate did not review ({(now or 'absent')[:12]} "
                       f"vs reviewed {blob[:12]})")
        reviewed_mode = manifest.get("modes", {}).get(rel)
        if reviewed_mode:
            ls = subprocess.run(["git", "-C", str(root), "ls-tree", commit, "--", rel], capture_output=True, text=True)
            merged_mode = ls.stdout.split(" ", 1)[0] if ls.returncode == 0 and ls.stdout else None
            if merged_mode and merged_mode != reviewed_mode:
                out.append(f"{rel} merged with mode {merged_mode}; the review saw {reviewed_mode}")
    for rel in manifest.get("deleted", []):
        if changed_mod.blob_at(root, commit, rel) is not None:
            out.append(f"{rel} was reviewed as deleted but exists in the merge")
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="check that a merge matches the reviewed manifest.")
    parser.add_argument("--root", type=Path, default=Path("."), help="repository root (default: .)")
    g = parser.add_mutually_exclusive_group(required=True)
    g.add_argument("--manifest", type=Path, help="a gate manifest file")
    g.add_argument("--latest", action="store_true", help="use the newest manifest under .algol/runs/")
    parser.add_argument("--commit", required=True, help="the merge commit to check")
    parser.add_argument("--against", default=None, help="compare with this ref instead of the commit's first parent")
    args = parser.parse_args(argv)

    path = latest_manifest(args.root) if args.latest else args.manifest
    if args.latest:
        print("merge_check: --latest reads the newest manifest in the working tree, which anyone who can "
              "write the checkout can forge; pass --manifest from a store the author cannot write",
              file=sys.stderr)
    if path is None or not path.is_file():
        print("merge_check: no manifest found", file=sys.stderr)
        return 2
    try:
        manifest = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        print(f"merge_check: unreadable manifest {path}: {exc}", file=sys.stderr)
        return 2
    diffs = compare(args.root, manifest, args.commit, args.against)
    if diffs:
        for d in diffs:
            print(f"merge_check: MISMATCH: {d}", file=sys.stderr)
        return MISMATCH
    print(f"merge_check: {args.commit} matches the review in {path.name}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
