#!/usr/bin/env python3
"""Path glob matching for policy globs, with globstar (`**`) semantics.

Policy authors write globs like `docs/**` (everything under docs) and
`**/*.py` (every .py at any depth, including the root). Python's stdlib glob and
pathlib.match do not agree with that intuition, so Algol translates a policy
glob to a regex once and matches relative POSIX paths against it.

Shared by the collectors (brevlint, seclint) and later the router, so path
selection means the same thing everywhere.

Rules:
  **/   matches zero or more directories
  **    matches any characters, slashes included
  *     matches any characters except a slash
  ?     matches a single character except a slash
Everything else is literal.
"""
from __future__ import annotations

import re
from pathlib import Path, PureWindowsPath


def norm_rel(path) -> str:
    """A relative path as POSIX, with a leading "./" prefix removed.

    Strips the "./" prefix only, never str.lstrip("./"), which would also eat
    the leading dot of a dotfile path like ".github/workflows/ci.yml"."""
    p = str(path).replace("\\", "/")
    while p.startswith("./"):
        p = p[2:]
    return p


def repo_relative(path, root) -> str | None:
    """`path` relative to the repo `root`, as POSIX, or None when `path` is
    absolute and lies outside the root.

    Policy globs are repo-relative, so an absolute path (Claude Code hooks pass
    absolute file paths) must be made relative before matching. Matching the
    absolute path itself would let `**/auth*/**` match a parent folder outside
    the repo and keep `migrations/**` from ever matching."""
    raw = str(path)
    if not (Path(raw).is_absolute() or PureWindowsPath(raw).is_absolute()):
        return norm_rel(raw)
    try:
        return Path(raw).resolve().relative_to(Path(root).resolve()).as_posix()
    except ValueError:
        return None


def glob_to_regex(pattern: str) -> re.Pattern:
    i, n = 0, len(pattern)
    out = ""
    while i < n:
        if pattern[i : i + 3] == "**/":
            out += "(?:.*/)?"
            i += 3
        elif pattern[i : i + 2] == "**":
            out += ".*"
            i += 2
        elif pattern[i] == "*":
            out += "[^/]*"
            i += 1
        elif pattern[i] == "?":
            out += "[^/]"
            i += 1
        else:
            out += re.escape(pattern[i])
            i += 1
    # DOTALL and \Z: a file name containing a newline still matches `**`, and
    # `$` cannot match just before a trailing newline.
    return re.compile(out + r"\Z", re.DOTALL)


def matches(pattern: str, rel_posix_path: str) -> bool:
    return glob_to_regex(pattern).match(rel_posix_path) is not None


def collect_targets(files, root, globs=()) -> list[tuple[Path, str]]:
    """The files a collector should read, as (path to read, name to report).

    Explicit `files` are read relative to `root` unless absolute; files matched
    by `globs` are found under `root`. Every reported name is repo-relative
    POSIX when the file is inside the root, so collector rows key the same way
    the gate and the record do. A file named twice is collected once."""
    root = Path(root)
    out: list[tuple[Path, str]] = []
    seen: set[str] = set()

    def add(read: Path, name: str) -> None:
        if name not in seen:
            seen.add(name)
            out.append((read, name))

    for f in files:
        raw = str(f)
        rel = repo_relative(raw, root)
        if rel is None:
            add(Path(raw), Path(raw).as_posix())   # absolute and outside the root
        elif Path(raw).is_absolute():
            add(Path(raw), rel)
        else:
            add(root / rel, rel)
    for p in iter_matching_files(root, list(globs)):
        add(p, p.relative_to(root).as_posix())
    return out


def iter_matching_files(root: Path, patterns) -> list[Path]:
    """Every file under root whose relative POSIX path matches any pattern.

    Returns a sorted, de-duplicated list, so output is deterministic.
    """
    regexes = [glob_to_regex(p) for p in patterns]
    if not regexes:
        return []
    found: list[Path] = []
    for p in sorted(root.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(root).as_posix()
        if any(r.match(rel) for r in regexes):
            found.append(p)
    return found
