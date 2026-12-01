#!/usr/bin/env python3
"""changed: list a change's files, so the rest of Algol can run on a diff.

Algol is a per-change tool, but the collectors and the router need to be told
what changed. This reads that from git: a PR range (base...head), a branch vs
the working tree, or the staged index. Paths come back relative to --root (the
directory the policy globs are relative to, where `.algol/` lives), so they line
up with `routing.json` and `scanner-rules.json` even when the repo root is a
level up.

Deleted files are excluded (there is nothing to scan), and only paths that
exist under --root are returned.

Floor: Python 3.11+, stdlib only.

Usage:
  python changed.py --root . --base origin/main                 # base..worktree
  python changed.py --root . --base origin/main --head HEAD     # PR range base...head
  python changed.py --root . --staged                           # the staged index
Writes one path per line to stdout (or --out); feed it to router --changed-from
or to gate.py.
"""
from __future__ import annotations

import argparse
import hashlib
import os
import re
import subprocess
import sys
from pathlib import Path


def _parse_names(output: str) -> list[str]:
    """Split `git diff -z` output. Entries are NUL-terminated and verbatim, so a
    path is never stripped: leading or trailing spaces are part of the name."""
    return [name for name in output.split("\0") if name]


def _git_diff_args(base: str | None, head: str | None, staged: bool) -> list[str]:
    # --relative makes paths relative to the -C directory; --diff-filter=d drops
    # deletions; --name-only is all we need. -z prints each path verbatim and
    # NUL-terminated; without it git C-quotes non-ASCII paths ("caf\303\251.py"),
    # which then fail the is_file() check and drop out of the change silently.
    # --no-renames reports a rename as a deletion plus an addition, so the old
    # path routes too: moving a guarded file to an unguarded name still escalates.
    args = ["diff", "--name-only", "-z", "--relative", "--no-renames", "--diff-filter=d"]
    if staged:
        args.append("--cached")
    elif base and head:
        args.append(f"{base}...{head}")  # triple-dot: what head added since base
    elif base:
        args.append(base)                # base vs the working tree
    return args


def changed_files(root: str | Path = ".", base: str | None = None,
                  head: str | None = None, staged: bool = False) -> list[str]:
    """Return changed files as paths relative to root. Raises RuntimeError if git
    fails (not a repo, unknown ref)."""
    root = Path(root)
    cmd = ["git", "-C", str(root), *_git_diff_args(base, head, staged)]
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="surrogateescape")
    if proc.returncode != 0:
        raise RuntimeError(f"git diff failed: {proc.stderr.strip() or proc.stdout.strip()}")
    names = _parse_names(proc.stdout)
    if staged or head:
        # The snapshot under review is the index or the head ref, not the
        # working tree, so a file need not exist on disk to be part of it.
        return names
    # Against the working tree, a new file the author has not added to git is
    # part of the change too; git diff alone never lists it.
    names += [n for n in untracked_files(root) if n not in names]
    return [n for n in names if (root / n).is_file()]


def locally_excluded_files(root: str | Path) -> list[str]:
    """Untracked files hidden only by .git/info/exclude, a local ignore list that
    is never committed. A file hidden this way is invisible to a working-tree
    review, so the gate reports it."""
    root = Path(root)
    git_dir = subprocess.run(["git", "-C", str(root), "rev-parse", "--git-dir"], capture_output=True, text=True)
    if git_dir.returncode != 0:
        return []
    exclude = Path(git_dir.stdout.strip())
    exclude = (exclude if exclude.is_absolute() else root / exclude) / "info" / "exclude"
    if not exclude.is_file() or not exclude.read_text(encoding="utf-8", errors="replace").strip():
        return []
    proc = subprocess.run(["git", "-C", str(root), "ls-files", "--others", "--ignored", "-z",
                           f"--exclude-from={exclude}"], capture_output=True, text=True,
                          encoding="utf-8", errors="surrogateescape")
    return _parse_names(proc.stdout) if proc.returncode == 0 else []


def untracked_files(root: str | Path) -> list[str]:
    """New files git does not track yet, ignored files excluded, relative to root."""
    proc = subprocess.run(["git", "-C", str(root), "ls-files", "--others", "--exclude-standard", "-z"],
                          capture_output=True, text=True, encoding="utf-8", errors="surrogateescape")
    if proc.returncode != 0:
        raise RuntimeError(f"git ls-files failed: {proc.stderr.strip()}")
    return _parse_names(proc.stdout)


def deleted_files(root: str | Path = ".", base: str | None = None,
                  head: str | None = None, staged: bool = False) -> list[str]:
    """Files the change deletes, relative to root. There is nothing to scan, but a
    deletion still routes: deleting a migration or an auth module is a change to
    an undo-cost path. Raises RuntimeError if git fails."""
    root = Path(root)
    args = [a if a != "--diff-filter=d" else "--diff-filter=D" for a in _git_diff_args(base, head, staged)]
    proc = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True,
                          encoding="utf-8", errors="surrogateescape")
    if proc.returncode != 0:
        raise RuntimeError(f"git diff failed: {proc.stderr.strip() or proc.stdout.strip()}")
    return _parse_names(proc.stdout)


def snapshot_reader(root: str | Path = ".", head: str | None = None, staged: bool = False):
    """A function rel -> text for the snapshot under review: the staged index with
    --staged, the head ref with --head, else the working tree. Reading the
    snapshot, not the working tree, means unstaged edits cannot leak into a
    staged review and a PR range is reviewed as committed. Returns None for a
    file that cannot be read as UTF-8 text."""
    root = Path(root)
    spec = None
    if staged:
        spec = ":{}"
    elif head:
        spec = head + ":{}"

    def read(rel: str) -> str | None:
        if spec is None:
            p = root / rel
            try:
                p.resolve().relative_to(root.resolve())
            except (ValueError, OSError):
                return None  # a symlink out of the repository is not read into a review
            try:
                return p.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError):
                return None
        # git show resolves the path from the repository root unless it starts
        # with ./, which makes it relative to -C like the diff's --relative paths.
        proc = subprocess.run(["git", "-C", str(root), "show", spec.format("./" + rel)],
                              capture_output=True)
        if proc.returncode != 0:
            return None
        try:
            return proc.stdout.decode("utf-8")
        except UnicodeDecodeError:
            return None

    read.snapshot = "staged index" if staged else (f"head {head}" if head else "working tree")
    return read


def _git_out(root: Path, *args: str, env: dict | None = None) -> str:
    proc = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, env=env)
    if proc.returncode != 0:
        raise RuntimeError(f"git {' '.join(args[:2])} failed: {proc.stderr.strip() or proc.stdout.strip()}")
    return proc.stdout.strip()


def pin_snapshot(root: str | Path, base: str | None, head: str | None,
                 staged: bool) -> tuple[str | None, str | None, str]:
    """Resolve the change under review to fixed object ids once, before anything
    is read, so a moving branch or a re-staged index cannot change what is
    reviewed partway through. Returns (base, head, label):

      --head      head resolves to its commit id, base to its commit id.
      --staged    the index is written to a tree and wrapped in a snapshot commit whose parent
                  is HEAD; base is HEAD. The
                  commit object is never referenced by a branch.
      neither     the working tree cannot be pinned; head is None.

    Raises RuntimeError if git fails."""
    root = Path(root)
    resolve = lambda ref: _git_out(root, "rev-parse", "--verify", f"{ref}^{{commit}}")  # noqa: E731
    if staged:
        tree = _git_out(root, "write-tree")
        parent = resolve("HEAD")
        env = {**os.environ, "GIT_AUTHOR_NAME": "algol", "GIT_AUTHOR_EMAIL": "algol@localhost",
               "GIT_COMMITTER_NAME": "algol", "GIT_COMMITTER_EMAIL": "algol@localhost"}
        commit = _git_out(root, "commit-tree", tree, "-p", parent, "-m", "algol: staged snapshot", env=env)
        return parent, commit, f"staged index (snapshot {commit[:12]})"
    if head:
        sha = resolve(head)
        return (resolve(base) if base else None), sha, f"head {head} ({sha[:12]})"
    return (resolve(base) if base else None), None, "working tree (not pinned)"


def tree_of(root: str | Path, commit: str) -> str:
    return _git_out(Path(root), "rev-parse", f"{commit}^{{tree}}")


def blob_sha(data: bytes) -> str:
    """The id git gives these bytes as a blob, so a manifest can be compared with
    any later tree without storing the content."""
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def blob_at(root: str | Path, rev: str, rel: str) -> str | None:
    """The blob id of rel in rev, or None if rel is not in rev."""
    proc = subprocess.run(["git", "-C", str(root), "rev-parse", "--verify", "--quiet", f"{rev}:./{rel}"],
                          capture_output=True, text=True)
    return proc.stdout.strip() if proc.returncode == 0 else None


_HUNK = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@")
_C_ESCAPES = {"a": 7, "b": 8, "t": 9, "n": 10, "v": 11, "f": 12, "r": 13, '"': 34, "\\": 92}


def unquote_path(name: str) -> str:
    """Undo git's C-style quoting of a path in a patch header ("a\\tb.py"), which
    it applies to names with tabs, newlines, quotes or backslashes even when
    core.quotePath is off. An unquoted name is returned as is."""
    if len(name) < 2 or not (name.startswith('"') and name.endswith('"')):
        return name
    body, out, i = name[1:-1], bytearray(), 0
    while i < len(body):
        c = body[i]
        if c == "\\" and i + 1 < len(body):
            nxt = body[i + 1]
            if nxt in _C_ESCAPES:
                out.append(_C_ESCAPES[nxt])
                i += 2
                continue
            if body[i + 1:i + 4].isdigit() and len(body[i + 1:i + 4]) == 3:
                out.append(int(body[i + 1:i + 4], 8))
                i += 4
                continue
        out += c.encode("utf-8", "surrogateescape")
        i += 1
    return out.decode("utf-8", "surrogateescape")


def parse_line_ranges(patch: str) -> dict[str, list[tuple[int, int]]]:
    """Parse `git diff -U0 --no-prefix` output into the new-side line ranges each
    file's hunks touched. A pure deletion is recorded as the one line it sits
    next to, so a finding about the deletion can still anchor there."""
    out: dict[str, list[tuple[int, int]]] = {}
    current: str | None = None
    in_header = False
    for line in patch.splitlines():
        if line.startswith("diff --git "):
            in_header, current = True, None
            continue
        # A file header only appears between "diff --git" and the first hunk;
        # an added line that happens to read "++ x" shows up as "+++ x" later.
        if in_header and line.startswith("+++ "):
            # git ends a header with a tab when the name contains a space.
            name = unquote_path(line[4:].removesuffix("\t"))
            current = None if name == "/dev/null" else name
            if current is not None:
                out.setdefault(current, [])
            continue
        if line.startswith("@@"):
            in_header = False
        m = _HUNK.match(line)
        if m and current is not None:
            start = int(m.group(1))
            count = 1 if m.group(2) is None else int(m.group(2))
            end = start + count - 1 if count > 0 else start
            out[current].append((max(start, 1), max(end, 1)))
    return out


def changed_lines(root: str | Path = ".", base: str | None = None, head: str | None = None,
                  staged: bool = False, paths: list[str] | None = None) -> dict[str, list[tuple[int, int]]]:
    """The new-side line ranges the change touched, per file relative to root.
    Raises RuntimeError if git fails."""
    root = Path(root)
    # --text: a NUL byte or a "-diff" attribute must not turn a file's changed
    # lines into "Binary files differ", which would leave a model with no lines.
    args = ["diff", "-U0", "--text", "--no-prefix", "--no-color", "--relative", "--no-renames",
            "--diff-filter=d"]
    if staged:
        args.append("--cached")
    elif base and head:
        args.append(f"{base}...{head}")
    elif base:
        args.append(base)
    if paths:
        args += ["--", *paths]
    cmd = ["git", "-c", "core.quotePath=false", "-C", str(root), *args]
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="surrogateescape")
    if proc.returncode != 0:
        raise RuntimeError(f"git diff failed: {proc.stderr.strip() or proc.stdout.strip()}")
    ranges = parse_line_ranges(proc.stdout)
    if not staged and not head:
        # An untracked file is new in its entirety.
        for rel in untracked_files(root):
            if paths and rel not in paths:
                continue
            try:
                count = (root / rel).read_bytes().count(b"\n") + 1
            except OSError:
                continue
            ranges.setdefault(rel, [(1, max(count, 1))])
    return ranges


_OLD_HUNK = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@")
MAX_REMOVED_PER_FILE = 400


def removed_lines(root: str | Path = ".", base: str | None = None, head: str | None = None,
                  staged: bool = False) -> dict[str, list[tuple[int, str]]]:
    """The lines the change removes, per file: (the new-side line the removal
    sits at, the removed text). Deleted files are included, anchored at line 0.
    Raises RuntimeError if git fails."""
    root = Path(root)
    args = ["diff", "-U0", "--text", "--no-prefix", "--no-color", "--relative", "--no-renames"]
    if staged:
        args.append("--cached")
    elif base and head:
        args.append(f"{base}...{head}")
    elif base:
        args.append(base)
    proc = subprocess.run(["git", "-c", "core.quotePath=false", "-C", str(root), *args],
                          capture_output=True, text=True, encoding="utf-8", errors="surrogateescape")
    if proc.returncode != 0:
        raise RuntimeError(f"git diff failed: {proc.stderr.strip() or proc.stdout.strip()}")
    out: dict[str, list[tuple[int, str]]] = {}
    old_name = new_name = None
    in_header = False
    anchor = 0
    for line in proc.stdout.splitlines():
        if line.startswith("diff --git "):
            in_header, old_name, new_name = True, None, None
            continue
        if in_header and line.startswith("--- "):
            n = unquote_path(line[4:].removesuffix("\t"))
            old_name = None if n == "/dev/null" else n
            continue
        if in_header and line.startswith("+++ "):
            n = unquote_path(line[4:].removesuffix("\t"))
            new_name = None if n == "/dev/null" else n
            continue
        m = _OLD_HUNK.match(line)
        if m:
            in_header = False
            anchor = int(m.group(1)) if new_name else 0
            continue
        if not in_header and line.startswith("-"):
            name = new_name or old_name
            if name is None:
                continue
            bucket = out.setdefault(name, [])
            if len(bucket) < MAX_REMOVED_PER_FILE:
                bucket.append((anchor, line[1:]))
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="list a change's files for Algol.")
    parser.add_argument("--root", type=Path, default=Path("."), help="dir the paths are relative to (where .algol/ lives)")
    parser.add_argument("--base", default=None, help="base ref (base..worktree, or base...head with --head)")
    parser.add_argument("--head", default=None, help="head ref; with --base, uses the PR range base...head")
    parser.add_argument("--staged", action="store_true", help="use the staged index instead of a ref")
    parser.add_argument("--out", type=Path, default=None, help="write here (default: stdout)")
    args = parser.parse_args(argv)

    if not args.staged and not args.base:
        print("changed: pass --base REF (optionally --head), or --staged", file=sys.stderr)
        return 2
    try:
        files = changed_files(args.root, args.base, args.head, args.staged)
    except RuntimeError as exc:
        print(f"changed: {exc}", file=sys.stderr)
        return 2

    payload = "".join(f"{p}\n" for p in files)
    if args.out is not None:
        args.out.write_text(payload, encoding="utf-8")
        print(f"changed: wrote {len(files)} paths to {args.out}", file=sys.stderr)
    else:
        sys.stdout.write(payload)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
