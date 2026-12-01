#!/usr/bin/env python3
"""signatures: accept a decision only when a person signed it.

`decide.py --by` records whatever name it is given, and an agent that can write
the repository can run decide.py too. A decision is attributable only if the
commit that added its line to `.algol/events.jsonl` carries a signature from a
key the project trusts. This module maps each event line to the commit that
added it (git blame) and checks that commit with `git verify-commit` against an
allowed-signers file, the same mechanism git uses for SSH commit signing.

The allowed-signers file is `.algol/allowed_signers`, in git's
gpg.ssh.allowedSignersFile format. Read it from a trusted ref (the gate's
--policy-ref) so a change cannot add its own signer.

An event line that is not committed yet, or is in an unsigned commit, or is
signed by a key not in the file, does not count. GPG-signed commits are checked
by git's usual gpg configuration; the allowed-signers file applies to SSH keys.

Floor: Python 3.11+, stdlib only; requires git.
"""
from __future__ import annotations

import json
import subprocess
import tempfile
from pathlib import Path

SIGNERS_PATH = ".algol/allowed_signers"
EVENTS_PATH = ".algol/events.jsonl"


class SignatureError(Exception):
    """Signed decisions were required but could not be checked."""


def allowed_signers(root: Path, ref: str | None) -> str:
    """The allowed-signers text, from `ref` when given, else the working tree."""
    if ref is not None:
        proc = subprocess.run(["git", "-C", str(root), "show", f"{ref}:./{SIGNERS_PATH}"],
                              capture_output=True)
        if proc.returncode != 0:
            raise SignatureError(f"no {SIGNERS_PATH} at {ref}; signed decisions cannot be checked")
        text = proc.stdout.decode("utf-8", "replace")
    else:
        path = root / SIGNERS_PATH
        if not path.is_file():
            raise SignatureError(f"no {SIGNERS_PATH}; signed decisions cannot be checked")
        text = path.read_text(encoding="utf-8")
    if not any(ln.strip() and not ln.lstrip().startswith("#") for ln in text.splitlines()):
        raise SignatureError(f"{SIGNERS_PATH} lists no signers")
    return text


def event_commits(root: Path, rev: str | None) -> list[tuple[str, dict]]:
    """Each event in events.jsonl with the commit that added its line, from git
    blame at `rev` (or the working tree). Uncommitted lines get an all-zero id."""
    args = ["git", "-C", str(root), "blame", "--porcelain"]
    if rev:
        args.append(rev)
    args += ["--", EVENTS_PATH]
    proc = subprocess.run(args, capture_output=True, text=True, errors="replace")
    if proc.returncode != 0:
        return []  # no events file in this snapshot: no decision is signed
    out: list[tuple[str, dict]] = []
    sha = None
    for line in proc.stdout.splitlines():
        if line.startswith("\t"):
            try:
                ev = json.loads(line[1:])
            except json.JSONDecodeError:
                continue
            if isinstance(ev, dict) and sha:
                out.append((sha, ev))
            continue
        head = line.split(" ", 1)[0]
        if len(head) == 40 and all(c in "0123456789abcdef" for c in head):
            sha = head
    return out


def verified_commits(root: Path, shas: set[str], signers: str) -> set[str]:
    """The subset of commits whose signature git verifies against `signers`."""
    good: set[str] = set()
    with tempfile.NamedTemporaryFile("w", suffix="-allowed_signers", delete=False) as fh:
        fh.write(signers)
        signers_file = fh.name
    try:
        for sha in shas:
            if set(sha) == {"0"}:
                continue
            proc = subprocess.run(["git", "-C", str(root), "-c", f"gpg.ssh.allowedSignersFile={signers_file}",
                                   "verify-commit", sha], capture_output=True)
            if proc.returncode == 0:
                good.add(sha)
    finally:
        Path(signers_file).unlink(missing_ok=True)
    return good


def unsigned_decisions(record, root: Path, signers: str, rev: str | None) -> list[str]:
    """Ids of findings whose current disposition has no matching event line in a
    commit signed by an allowed signer."""
    events = event_commits(root, rev)
    good = verified_commits(root, {sha for sha, _ in events}, signers)
    signed = {(ev.get("finding"), str(ev.get("state", ""))) for sha, ev in events if sha in good}
    out = []
    for f in record.findings:
        if f.disposition is None:
            continue
        state = f.disposition.state
        if not any(s == state and isinstance(fid, str) and (fid == f.id or (len(fid) >= 6 and f.id.startswith(fid)))
                   for fid, s in signed):
            out.append(f.id)
    return out
