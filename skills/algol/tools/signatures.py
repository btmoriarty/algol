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

An event line that is not committed yet, is in an unsigned commit, is signed
with anything other than SSH, or is signed by a key not in the file, does not
count. The check pins git's signing programs and ignores global and system git
configuration, so a repository cannot point verification at a program that
always says yes.

Floor: Python 3.11+, stdlib only; requires git.
"""
from __future__ import annotations

import json
import os
import shutil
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


# Configuration that would let the repository or the user change how a signature
# is checked. Each is pinned on the command line, which overrides every config
# file, and the global and system files are not read at all.
_NEUTRAL_GIT_ENV = {"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}


def _is_ssh_signed(root: Path, sha: str) -> bool:
    """True when the commit carries an SSH signature. Only SSH signatures are
    checked against allowed_signers; any other format is refused rather than
    handed to a gpg program the repository could configure."""
    proc = subprocess.run(["git", "-C", str(root), "cat-file", "commit", sha], capture_output=True,
                          text=True, errors="replace", env={**os.environ, **_NEUTRAL_GIT_ENV})
    return proc.returncode == 0 and "gpgsig -----BEGIN SSH SIGNATURE-----" in proc.stdout


def verified_commits(root: Path, shas: set[str], signers: str) -> set[str]:
    """The subset of commits whose SSH signature git verifies against `signers`,
    with the signing programs pinned and global and system git config ignored."""
    good: set[str] = set()
    # A fixed system path first, so a PATH entry cannot stand in for ssh-keygen.
    ssh_keygen = next((p for p in ("/usr/bin/ssh-keygen", "/bin/ssh-keygen") if os.path.isfile(p)),
                      shutil.which("ssh-keygen") or "ssh-keygen")
    with tempfile.NamedTemporaryFile("w", suffix="-allowed_signers", delete=False) as fh:
        fh.write(signers)
        signers_file = fh.name
    try:
        for sha in shas:
            if set(sha) == {"0"} or not _is_ssh_signed(root, sha):
                continue
            proc = subprocess.run(
                ["git", "-C", str(root),
                 "-c", f"gpg.ssh.allowedSignersFile={signers_file}",
                 "-c", f"gpg.ssh.program={ssh_keygen}",
                 "-c", "gpg.ssh.revocationFile=",
                 "-c", "gpg.program=false", "-c", "gpg.openpgp.program=false", "-c", "gpg.x509.program=false",
                 "verify-commit", sha],
                capture_output=True, env={**os.environ, **_NEUTRAL_GIT_ENV})
            if proc.returncode == 0:
                good.add(sha)
    finally:
        Path(signers_file).unlink(missing_ok=True)
    return good


def event_matches(ev: dict, finding) -> bool:
    """An event is about a finding only when it names the same file, line and
    claim, not merely the same id: an id is read from the record, which whoever
    controls the record can edit."""
    try:
        return (ev.get("file") == finding.file and int(ev.get("line", -1)) == finding.line
                and ev.get("claim") == finding.claim)
    except (TypeError, ValueError):
        return False


def decision_verified(finding, events: list[tuple[str, dict]], good: set[str]) -> bool:
    """A finding's disposition is verified when the latest event about its
    location is in a signed commit, records the same state, and was made on the
    evidence the finding carries now."""
    d = finding.disposition
    about = [(sha, ev) for sha, ev in events if event_matches(ev, finding)]
    if d is None or not about:
        return False
    sha, ev = about[-1]  # only the latest decision about a location counts
    if sha not in good or str(ev.get("state", "")) != d.state:
        return False
    digest = finding.decision_digest()
    return bool(digest) and ev.get("evidence_sha256") == digest and d.evidence_sha256 == digest


def proposal_verified(file: str, line: int, claim: str, state: str, digest: str,
                      events: list[tuple[str, dict]], good: set[str]) -> bool:
    """True when the latest event for this location is in a signed commit,
    records this state, and carries this digest, the one the current run
    computed for the finding. An empty digest never verifies."""
    class _Loc:  # the fields event_matches reads
        pass
    loc = _Loc()
    loc.file, loc.line, loc.claim = file, line, claim
    about = [(sha, ev) for sha, ev in events if event_matches(ev, loc)]
    if not digest or not about:
        return False
    sha, ev = about[-1]
    return sha in good and str(ev.get("state", "")) == state and ev.get("evidence_sha256") == digest


def unsigned_decisions(record, root: Path, signers: str, rev: str | None) -> list[str]:
    """Ids of findings whose disposition is not verified: no latest event for
    its location in a commit signed by an allowed signer, a different state, or
    evidence that changed since the signed decision."""
    events = event_commits(root, rev)
    good = verified_commits(root, {sha for sha, _ in events}, signers)
    return [f.id for f in record.findings if f.disposition is not None and not decision_verified(f, events, good)]
