#!/usr/bin/env python3
"""The governed record: one place where findings and human decisions persist.

reconcile writes findings here; a human attaches a disposition to each. The
record lives on disk as a plain file under version control, so what a project
decided and why is a diffable part of its history.

Two invariants define the model:

  1. Provenance is never lost. A finding keeps every observation that produced
     it, each with its source and its verification tier. Merging observations
     never relabels one; a heuristic stays heuristic.
  2. A disposition is not permanent. Each accept, suppress, or defer records the
     one to three conditions that would reopen it (reopens-if). A decision with
     no reopens-if is allowed but flagged, because a permanent verdict is the
     thing this model exists to prevent.

Floor: Python 3.11+, stdlib only.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field, asdict

# Verification tiers, lowest to highest. A tier comes from a source, never from
# merging. "verified" means a deterministic verifier directly established the
# claimed condition and kept the evidence to reproduce it (an evidence-locked-uat
# FAIL is the reference). "model_corroborated" means a model panel independently
# supported the finding but did not deterministically establish it (a gauntlet [V]
# anchor). "heuristic" is a deterministic collector rule firing, a signal, not a
# proven defect.
TIERS = ("hypothesis", "heuristic", "inference", "model_corroborated", "verified")
TIER_RANK = {t: i for i, t in enumerate(TIERS)}

DISPOSITION_STATES = ("accept", "suppress", "defer")

# A support verdict says whether a finding's quoted evidence carries the claim
# made from it. It is not a disposition and not an observation: it suppresses
# nothing by itself, and it stays out of the observation list so that recording
# one cannot change a finding's evidence digest and stale every human decision
# on it. See docs/support-check-spec.md.
SUPPORT_VERDICTS = ("supported", "unsupported", "unable")

# The highest tier each source can produce. A record loaded from disk is held to
# these, so a hand-edited record cannot label a collector row "verified".
SOURCE_CEILING = {"evidence-locked-uat": "verified", "gauntlet": "model_corroborated",
                  "applying-formal-rigor": "inference",
                  # A model finding whose quoted evidence is not in the change. It is
                  # recorded rather than dropped, so nothing is lost silently, but its
                  # quote could not be located, so it is capped at the bottom tier.
                  "policy-review-unanchored": "hypothesis"}


def clamp_tier(source: str, tier: str) -> str:
    cap = SOURCE_CEILING.get(source, "heuristic")
    return cap if TIER_RANK.get(tier, 0) > TIER_RANK[cap] else tier


# The Algol-native deterministic collectors. Their rows are the review floor: a
# cheap, mechanical signal, deliberately weak and meant to grow. A finding whose
# every observation comes from a floor source is "floor", so a reader (and the
# gate) can keep it out of the way of a real engine's finding instead of showing
# a lint nit as a peer. This is a presentation label; provenance is still kept.
# policy-review-unanchored joins them for the same reason, from the other direction:
# a model finding whose quote is not in the change is kept for the reader but must
# not stand beside a finding whose evidence was located, and must not make the gate
# demand a decision on a claim nobody can check.
FLOOR_SOURCES = ("seclint", "brevlint", "policy-review-unanchored")

# Exposed-secret rules are never floor. A committed credential is urgent whether
# or not a real engine looked at it, so it is never shown as a quiet count.
NEVER_FLOOR_CLAIMS = ("seclint/aws-access-key", "seclint/private-key", "seclint/hardcoded-password")


@dataclass(frozen=True)
class Observation:
    source: str          # e.g. "brevlint", "gauntlet"
    tier: str            # one of TIERS
    confidence: float    # 0.0 to 1.0
    evidence: str
    message: str = ""

    def __post_init__(self) -> None:
        if self.tier not in TIER_RANK:
            raise ValueError(f"unknown tier: {self.tier}")


@dataclass
class Disposition:
    state: str                       # one of DISPOSITION_STATES
    rationale: str
    reopens_if: list[str] = field(default_factory=list)
    by: str = ""
    # A digest of the evidence the decision was made on (Finding.evidence_digest
    # at decision time). When the finding's evidence later differs, the decision
    # no longer covers it and the gate asks again. Empty for older decisions.
    evidence_sha256: str = ""

    def __post_init__(self) -> None:
        if self.state not in DISPOSITION_STATES:
            raise ValueError(f"unknown disposition state: {self.state}")


def location_id(file: str, line: int, claim: str, salt: int = 0) -> str:
    """The id a finding gets when it is first seen: a hash of where it was found.
    A nonzero salt disambiguates a new finding whose location hash is already
    held by a finding that has since moved."""
    key = f"{file}:{line}:{claim}" + (f"#{salt}" if salt else "")
    return hashlib.sha1(key.encode("utf-8")).hexdigest()[:12]


@dataclass
class Finding:
    file: str
    line: int
    claim: str
    observations: list[Observation] = field(default_factory=list)
    disposition: Disposition | None = None
    # The id is assigned once, from the location where the finding was first
    # seen, and then persisted in the record. When reconcile re-anchors a finding
    # to a new line (its code moved), the line changes and the id does not, so a
    # disposition attached by id stays attached.
    stable_id: str = ""
    # The digest of the evidence this finding carried the last time it fired:
    # the evidence of that run only, not everything it has ever carried, so a
    # file restored to an earlier version does not match a later decision.
    current_digest: str = ""
    # The support check's verdict on this finding, when one has been folded in:
    # {verdict, reason, engine, by, evidence_sha256, reopens_if}. Advisory. It
    # carries its own digest for the same reason a disposition does, so a verdict
    # formed on evidence the finding no longer has is shown as stale, not trusted.
    support: dict | None = None

    @property
    def id(self) -> str:
        return self.stable_id or location_id(self.file, self.line, self.claim)

    def evidence_digest(self) -> str:
        """A digest of the distinct evidence every source has cited for this
        finding. Rewording by a model does not change it; new or changed evidence
        (edited code, a new blob of a governance file) does."""
        seen = sorted({o.evidence for o in self.observations})
        return hashlib.sha256("\n".join(seen).encode("utf-8")).hexdigest()

    def decision_digest(self) -> str:
        """The digest a decision made now would record: the last run's digest when
        there is one, else a digest over every evidence string carried."""
        return self.current_digest or self.evidence_digest()

    def decision_is_current(self) -> bool:
        """True when the disposition was made on the evidence the finding carries
        now. A disposition with no digest is never current: it was not made
        through decide.py, or was made before decisions were bound to evidence,
        so it is asked again."""
        d = self.disposition
        return d is not None and bool(d.evidence_sha256) and d.evidence_sha256 == self.decision_digest()

    def support_is_current(self) -> bool:
        """True when a support verdict was formed on the evidence the finding
        carries now. A verdict with no digest is never current, and a stale one is
        kept rather than dropped, because the fact that the check ran is part of
        the record."""
        s = self.support
        if not isinstance(s, dict):
            return False
        return bool(s.get("evidence_sha256")) and s["evidence_sha256"] == self.decision_digest()

    @property
    def status(self) -> str:
        """Highest tier among observations. Honest because tiers come from
        sources, not from merging. 'verified' appears only when a deterministic
        verifier is present; 'model_corroborated' when a model panel is the
        strongest source. Neither is synthesized by merging."""
        if not self.observations:
            return "hypothesis"
        return max((o.tier for o in self.observations), key=lambda t: TIER_RANK[t])

    @property
    def is_floor(self) -> bool:
        """True when every observation is from a native collector, so the finding
        is the deterministic floor and no real engine has weighed in. A finding
        with no observations is not floor (it is a bare hypothesis), and an
        exposed secret is never floor."""
        if self.claim in NEVER_FLOOR_CLAIMS:
            return False
        return bool(self.observations) and all(o.source in FLOOR_SOURCES for o in self.observations)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "file": self.file,
            "line": self.line,
            "claim": self.claim,
            "status": self.status,
            "floor": self.is_floor,
            "observations": [asdict(o) for o in sorted(self.observations, key=_obs_key)],
            "disposition": asdict(self.disposition) if self.disposition else None,
            "support": self.support,
            "support_current": self.support_is_current() if self.support else False,
            "evidence_sha256": self.current_digest,
        }


def _obs_key(o: Observation) -> tuple:
    return (o.source, o.tier, o.message, o.evidence)


@dataclass
class Record:
    findings: list[Finding] = field(default_factory=list)
    deep_tier: dict | None = None   # a gauntlet verdict + conditions, if any

    def by_id(self) -> dict[str, Finding]:
        return {f.id: f for f in self.findings}

    def partition_floor(self) -> tuple[list[Finding], list[Finding]]:
        """(signal, floor): findings a real engine touched vs deterministic-floor
        only. Lets a consumer surface signal and keep the floor out of the way."""
        signal = [f for f in self.findings if not f.is_floor]
        floor = [f for f in self.findings if f.is_floor]
        return signal, floor

    def to_json(self) -> str:
        obj = {
            "algol_record": 1,
            "findings": [f.to_dict() for f in sorted(self.findings, key=lambda f: f.id)],
            "deep_tier": self.deep_tier,
        }
        return json.dumps(obj, indent=2, sort_keys=True) + "\n"

    @staticmethod
    def from_json(text: str) -> "Record":
        obj = json.loads(text)
        findings: list[Finding] = []
        for f in obj.get("findings", []):
            obs = [
                Observation(
                    source=o["source"],
                    tier=clamp_tier(o["source"], o["tier"]),
                    confidence=o.get("confidence", 1.0),
                    evidence=o.get("evidence", ""),
                    message=o.get("message", ""),
                )
                for o in f.get("observations", [])
            ]
            disp = None
            d = f.get("disposition")
            if d:
                disp = Disposition(
                    state=d["state"],
                    rationale=d.get("rationale", ""),
                    reopens_if=list(d.get("reopens_if", [])),
                    by=d.get("by", ""),
                    evidence_sha256=d.get("evidence_sha256", ""),
                )
            sup = f.get("support")
            if isinstance(sup, dict) and sup.get("verdict") in SUPPORT_VERDICTS:
                support = {"verdict": sup["verdict"], "reason": sup.get("reason", ""),
                           "engine": sup.get("engine", ""), "by": sup.get("by", ""),
                           "evidence_sha256": sup.get("evidence_sha256", ""),
                           "reopens_if": list(sup.get("reopens_if", []))}
            else:
                # An unknown verdict is dropped rather than carried. A verdict is
                # advisory, so losing one costs a rerun; honoring an invented one
                # would put a string nothing produced in front of the decision.
                support = None
            findings.append(
                Finding(file=f["file"], line=f["line"], claim=f["claim"], observations=obs,
                        disposition=disp, stable_id=f.get("id", ""),
                        current_digest=f.get("evidence_sha256", ""), support=support)
            )
        return Record(findings=findings, deep_tier=obj.get("deep_tier"))


def set_disposition(
    record: Record,
    finding_id: str,
    state: str,
    rationale: str,
    reopens_if: list[str] | None = None,
    by: str = "",
) -> Disposition:
    """Attach a disposition to a finding. Returns it. Raises if the id is unknown."""
    finding = record.by_id().get(finding_id)
    if finding is None:
        raise KeyError(f"no finding with id {finding_id}")
    disp = Disposition(state=state, rationale=rationale, reopens_if=list(reopens_if or []), by=by,
                       evidence_sha256=finding.decision_digest())
    finding.disposition = disp
    return disp


def dispositions_without_reopens(record: Record) -> list[str]:
    """Finding ids whose disposition has no reopens-if condition. A permanent
    verdict by default is exactly what the model warns about."""
    return [
        f.id
        for f in record.findings
        if f.disposition is not None and not f.disposition.reopens_if
    ]


def append_event(path, event: dict) -> None:
    """Append one JSON line to the record event log. The log is temporal by
    design, so a caller may include a timestamp; the record file itself stays
    timestamp-free and diffable."""
    from pathlib import Path

    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(event, sort_keys=True) + "\n")
