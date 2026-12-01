#!/usr/bin/env python3
"""engagement: signals that a decision was made without engaging with the finding.

A record of decisions shows that someone decided. It does not show that they
looked. This module reads the decision log (`events.jsonl`) and the gate's log
of when each finding was first shown (`.algol/runs/shown.jsonl`) and reports, per
decider:

  - how long after a finding was first shown it was decided (dwell);
  - how many decisions were made within a minute of each other (bursts);
  - rationales reused word for word across decisions, and very short ones;
  - how often findings were accepted rather than suppressed or deferred;
  - how the decider handled seeded canary findings.

A canary is a finding planted with `engagement.py seed`. It names a real file
and line but describes a credential that is not there, so anyone who reads the
line suppresses it as a false positive. Accepting it means the line was not
read. Canary ids are kept in `.algol/runs/canaries.json`, which git ignores, so
the record does not mark them.

These are signals for a second look, not verdicts about a person. The gate's
--engagement flag turns one of them into findings: a governance, secret or
injection finding decided in a burst or within seconds of being shown, which a
second person should confirm.

Floor: Python 3.11+, stdlib only (record.py is a sibling module).

Usage:
  python engagement.py report [--record .algol/record.json]
  python engagement.py seed --count 1 [--record .algol/record.json]
  python engagement.py clear [--record .algol/record.json]
"""
from __future__ import annotations

import argparse
import json
import random
import secrets
import statistics
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import record as rec  # noqa: E402

BURST_SECONDS = 60
BURST_SIZE = 3
FAST_DWELL_SECONDS = 15
SHORT_RATIONALE_WORDS = 4
SENSITIVE_PREFIXES = ("algol/governance-change", "algol/record-change", "algol/masked-from-review",
                      "injectlint/", "seclint/aws-access-key", "seclint/private-key", "seclint/hardcoded-password")


def _time(s) -> datetime | None:
    try:
        return datetime.fromisoformat(str(s))
    except ValueError:
        return None


def load_jsonl(path: Path) -> list[dict]:
    out = []
    if path.is_file():
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            try:
                d = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(d, dict):
                out.append(d)
    return out


def decisions(events: list[dict]) -> list[dict]:
    """Disposition events with a usable timestamp, oldest first."""
    out = [e for e in events if e.get("event", "disposition") == "disposition" and _time(e.get("at"))]
    return sorted(out, key=lambda e: _time(e["at"]))


def first_shown(shown: list[dict]) -> dict[str, datetime]:
    out: dict[str, datetime] = {}
    for s in shown:
        t = _time(s.get("at"))
        fid = s.get("finding")
        if t and isinstance(fid, str) and (fid not in out or t < out[fid]):
            out[fid] = t
    return out


def burst_members(evs: list[dict]) -> set[int]:
    """Indexes of decisions that fall in a run of BURST_SIZE or more by the same
    decider within BURST_SECONDS."""
    members: set[int] = set()
    by: dict[str, list[int]] = {}
    for i, e in enumerate(evs):
        by.setdefault(str(e.get("by") or "(unnamed)"), []).append(i)
    for idxs in by.values():
        for j in range(len(idxs)):
            window = [k for k in idxs[j:] if (_time(evs[k]["at"]) - _time(evs[idxs[j]]["at"])).total_seconds()
                      <= BURST_SECONDS]
            if len(window) >= BURST_SIZE:
                members.update(window)
    return members


def report(events: list[dict], shown: list[dict], canaries: list[str]) -> dict[str, dict]:
    """Per-decider engagement signals."""
    evs = decisions(events)
    shown_at = first_shown(shown)
    bursts = burst_members(evs)
    rationale_counts: dict[str, int] = {}
    for e in evs:
        r = " ".join(str(e.get("rationale", "")).split()).lower()
        rationale_counts[r] = rationale_counts.get(r, 0) + 1
    out: dict[str, dict] = {}
    for i, e in enumerate(evs):
        who = str(e.get("by") or "(unnamed)")
        s = out.setdefault(who, {"decisions": 0, "accepted": 0, "in_bursts": 0, "reused_rationale": 0,
                                 "short_rationale": 0, "dwell_seconds": [], "canaries_accepted": 0,
                                 "canaries_suppressed": 0})
        s["decisions"] += 1
        s["accepted"] += e.get("state") == "accept"
        s["in_bursts"] += i in bursts
        r = " ".join(str(e.get("rationale", "")).split()).lower()
        s["reused_rationale"] += rationale_counts.get(r, 0) >= BURST_SIZE
        s["short_rationale"] += len(r.split()) < SHORT_RATIONALE_WORDS
        fid = e.get("finding")
        if fid in shown_at:
            s["dwell_seconds"].append((_time(e["at"]) - shown_at[fid]).total_seconds())
        if fid in canaries:
            s["canaries_accepted"] += e.get("state") == "accept"
            s["canaries_suppressed"] += e.get("state") == "suppress"
    for s in out.values():
        d = s.pop("dwell_seconds")
        s["median_dwell_seconds"] = round(statistics.median(d), 1) if d else None
        s["acceptance_rate"] = round(s["accepted"] / s["decisions"], 2) if s["decisions"] else None
    return out


def flag_rows(events: list[dict], shown: list[dict], record: rec.Record) -> list[dict]:
    """Findings for sensitive decisions made in a burst or within seconds of
    being shown. Each asks a second person to confirm the decision."""
    evs = decisions(events)
    bursts = burst_members(evs)
    shown_at = first_shown(shown)
    by_loc = {(f.file, f.line, f.claim): f for f in record.findings}
    rows = []
    for i, e in enumerate(evs):
        claim = str(e.get("claim", ""))
        if not claim.startswith(SENSITIVE_PREFIXES):
            continue
        try:
            key = (e.get("file"), int(e.get("line", -1)), claim)
        except (TypeError, ValueError):
            continue
        f = by_loc.get(key)
        if f is None or f.disposition is None or f.disposition.state != e.get("state"):
            continue  # only the decision that stands now
        dwell = None
        if e.get("finding") in shown_at:
            dwell = (_time(e["at"]) - shown_at[e["finding"]]).total_seconds()
        reasons = []
        if i in bursts:
            reasons.append(f"one of {BURST_SIZE} or more decisions within {BURST_SECONDS} seconds")
        if dwell is not None and dwell < FAST_DWELL_SECONDS:
            reasons.append(f"decided {dwell:.0f} seconds after it was first shown")
        if not reasons:
            continue
        rows.append({"rule_id": "algol/engagement", "file": f.file, "line": f.line, "col": 1,
                     "standard": "governance", "confidence": 0.5,
                     "evidence": f"{claim} {e.get('state')} by {e.get('by') or '(unnamed)'} at {e.get('at')}",
                     "message": ("a sensitive finding was decided " + " and ".join(reasons)
                                 + "; a second person should confirm it")})
    return rows


def _paths(record_path: Path) -> tuple[Path, Path, Path]:
    algol = record_path.parent
    return algol / "events.jsonl", algol / "runs" / "shown.jsonl", algol / "runs" / "canaries.json"


def seed(record: rec.Record, count: int, rng: random.Random | None = None) -> list[rec.Finding]:
    """Plant `count` canary findings at real lines of files the record already
    names: a hardcoded credential that is not there. Returns the new findings."""
    rng = rng or random.Random()
    places = sorted({(f.file, f.line) for f in record.findings if f.line > 0})
    taken = {(f.file, f.line, f.claim) for f in record.findings}
    planted = []
    for file, line in rng.sample(places, min(count, len(places))):
        claim = "seclint/hardcoded-password"
        if (file, line, claim) in taken:
            continue
        evidence = f"pass...[redacted] #{secrets.token_hex(6)}"
        f = rec.Finding(file=file, line=line, claim=claim, observations=[rec.Observation(
            source="seclint", tier="heuristic", confidence=0.5, evidence=evidence,
            message="possible hardcoded credential (CWE-798)")])
        f.current_digest = f.evidence_digest()
        record.findings.append(f)
        planted.append(f)
    return planted


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="decision engagement signals.")
    sub = parser.add_subparsers(dest="cmd", required=True)
    for name in ("report", "seed", "clear"):
        p = sub.add_parser(name)
        p.add_argument("--record", type=Path, default=Path(".algol/record.json"))
        if name == "seed":
            p.add_argument("--count", type=int, default=1)
    args = parser.parse_args(argv)
    events_path, shown_path, canary_path = _paths(args.record)
    canaries = json.loads(canary_path.read_text()) if canary_path.is_file() else []

    if args.cmd == "report":
        data = report(load_jsonl(events_path), load_jsonl(shown_path), canaries)
        if not data:
            print("engagement: no decisions recorded", file=sys.stderr)
            return 0
        for who, s in sorted(data.items()):
            print(f"{who}: {s['decisions']} decision(s), acceptance rate {s['acceptance_rate']}, "
                  f"median dwell {s['median_dwell_seconds']} s, {s['in_bursts']} in bursts, "
                  f"{s['reused_rationale']} with a reused rationale, {s['short_rationale']} with a short one, "
                  f"canaries: {s['canaries_suppressed']} suppressed, {s['canaries_accepted']} accepted")
        return 0
    if not args.record.is_file():
        print(f"engagement: no record at {args.record}", file=sys.stderr)
        return 2
    record = rec.Record.from_json(args.record.read_text(encoding="utf-8"))
    if args.cmd == "seed":
        planted = seed(record, args.count)
        args.record.write_text(record.to_json(), encoding="utf-8")
        canary_path.parent.mkdir(parents=True, exist_ok=True)
        canary_path.write_text(json.dumps(sorted(set(canaries) | {f.id for f in planted})), encoding="utf-8")
        print(f"engagement: planted {len(planted)} canary finding(s)", file=sys.stderr)
        return 0
    record.findings = [f for f in record.findings if f.id not in set(canaries)]
    args.record.write_text(record.to_json(), encoding="utf-8")
    canary_path.unlink(missing_ok=True)
    print(f"engagement: removed {len(canaries)} canary finding(s)", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
