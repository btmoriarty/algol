#!/usr/bin/env python3
"""compose adapters: consume composed-discipline results into the record.

Algol routes two axes out rather than rebuilding them:

  testing     -> evidence-locked-uat, a blinded verifier whose deterministic judge
                 never rounds INCONCLUSIVE up to PASS
  efficiency  -> applying-formal-rigor, whose lens 4 derives a Big-O bound rather
                 than guessing it

Like the gauntlet adapter, these parse a documented minimal result shape into
observations reconcile folds into the record. A thin translator from each real
tool's output feeds this shape; Algol does not reimplement the disciplines.

The result shape (both):
  {"axis": "testing"|"efficiency",
   "verdict": "...",                      # optional, discipline-specific
   "findings": [{"file","line","claim","evidence","message","confidence","tier"?}]}

Floor: Python 3.11+, stdlib only (record.py is a sibling module).
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from record import Observation, TIER_RANK  # noqa: E402

Key = tuple  # (file, line, claim)


def _key(f: dict) -> Key:
    return (f.get("file", ""), int(f.get("line", 0)), f.get("claim", ""))


def _obs(source: str, tier: str, f: dict) -> Observation:
    return Observation(
        source=source,
        tier=tier,
        confidence=float(f.get("confidence", 1.0)),
        evidence=f.get("evidence", ""),
        message=f.get("message", ""),
    )


def parse_uat(result: dict) -> list[tuple[Key, Observation]]:
    """evidence-locked-uat. The verdict sets a ceiling, and a finding's own tier can
    only lower it, never raise it:

      FAIL with reproduction evidence  -> verified (a deterministic judge kept the proof)
      FAIL with no evidence            -> heuristic (a claim of failure, not a proof)
      PASS or any other verdict        -> heuristic (a pass cannot verify a defect)
      INCONCLUSIVE                     -> hypothesis (never rounded up)

    An inconclusive verdict with no findings still surfaces one. PASS with no
    findings produces nothing to disposition."""
    verdict = str(result.get("verdict", "")).upper()
    findings = result.get("findings", [])
    obs: list[tuple[Key, Observation]] = []

    ceiling = {"FAIL": "verified", "INCONCLUSIVE": "hypothesis"}.get(verdict, "heuristic")
    for f in findings:
        cap = ceiling
        ev = f.get("evidence")
        art = f.get("artifact")
        # verified needs the reproduction kept: evidence text and an artifact (a
        # file the verifier wrote, such as a failing test or a log) to check it by.
        if cap == "verified" and not (isinstance(ev, str) and ev.strip() and isinstance(art, str) and art.strip()):
            cap = "heuristic"  # verified means the evidence to reproduce it was kept
        tier = f.get("tier")
        if tier not in TIER_RANK or TIER_RANK[tier] > TIER_RANK[cap]:
            tier = cap  # a self-labeled tier never exceeds what the verdict supports
        obs.append((_key(f), _obs("evidence-locked-uat", tier, f)))

    if verdict == "INCONCLUSIVE" and not findings:
        synthetic = {"file": "", "line": 0, "claim": "evidence-locked-uat/inconclusive",
                     "evidence": "", "message": "verifier inconclusive; not a pass", "confidence": 1.0}
        obs.append((_key(synthetic), _obs("evidence-locked-uat", "hypothesis", synthetic)))
    return obs


def parse_rigor(result: dict) -> list[tuple[Key, Observation]]:
    """applying-formal-rigor. A derived complexity claim is reasoned from named
    theory, so it enters as inference by default, not verified."""
    obs: list[tuple[Key, Observation]] = []
    for f in result.get("findings", []):
        tier = f.get("tier")
        if tier not in TIER_RANK:
            tier = "inference"
        # rigor derives from theory; it never deterministically verifies. Cap at inference.
        if TIER_RANK[tier] > TIER_RANK["inference"]:
            tier = "inference"
        obs.append((_key(f), _obs("applying-formal-rigor", tier, f)))
    return obs
