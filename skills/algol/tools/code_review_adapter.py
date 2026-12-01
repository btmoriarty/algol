#!/usr/bin/env python3
"""code-review adapter: fold /code-review (or ultra) findings into evidence rows.

/code-review reports its findings as a list of objects with a file, a line, a
summary, a failure scenario, and optionally a category, a severity and a
verdict. That is the payload its ReportFindings call carries. This adapter
takes that list, as a JSON file, and normalizes it into the evidence-row shape
reconcile consumes, so a /code-review run enters the record without anyone
typing rows by hand.

Accepted input: a JSON object with a "findings" list, or a bare list.

Each finding becomes one row with rule_id "<engine>/<category>", where engine
is "code-review" (default) or "ultra". The category, not the summary, carries
identity: a model words the same finding differently on each run, and the record
keys on (file, line, rule_id), so a summary-based id would turn every rerun
into a new finding. Two findings with the same file, line and category in one
input are kept apart with a numeric suffix.

A model review is reasoned, not mechanically verified, so these rows enter
reconcile as heuristic like any collector's. A CONFIRMED verdict raises the
confidence recorded on the row, never the tier; only a verifying engine
(verify.py) raises a tier.

Floor: Python 3.11+, stdlib only (evidence.py is a sibling module).

Usage:
  python code_review_adapter.py findings.json --out rows.json
  python code_review_adapter.py findings.json --engine ultra --out rows.json
  python reconcile.py --collector rows.json --base .algol/record.json --out .algol/record.json
or fold it into a gate run directly:
  python gate.py --base main --code-review-output findings.json
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from evidence import EvidenceRow, rows_to_json  # noqa: E402
from policy_review import MAX_FIELD_CHARS, MAX_FINDINGS, safe_relpath  # noqa: E402

ENGINES = ("code-review", "ultra")

# Confidence recorded on the row by verdict. These are the reviewer's own
# signal, carried as information; they never change the verification tier.
_VERDICT_CONFIDENCE = {"CONFIRMED": 0.8, "PLAUSIBLE": 0.5}
_DEFAULT_CONFIDENCE = 0.6


class CodeReviewInputError(Exception):
    """The findings file did not match the expected shape."""


def _slug(text: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return s or "finding"


def validate(obj: object) -> list[dict]:
    findings = obj.get("findings") if isinstance(obj, dict) else obj
    if not isinstance(findings, list):
        raise CodeReviewInputError("input must be a list of findings or an object with a 'findings' list")
    if len(findings) > MAX_FINDINGS:
        raise CodeReviewInputError(f"input has {len(findings)} findings, over the limit of {MAX_FINDINGS}")
    for i, f in enumerate(findings):
        where = f"findings[{i}]"
        if not isinstance(f, dict):
            raise CodeReviewInputError(f"{where}: must be an object")
        for key in ("file", "summary"):
            if not isinstance(f.get(key), str) or not f[key].strip():
                raise CodeReviewInputError(f"{where}.{key}: required non-empty string")
        if not safe_relpath(f["file"]):
            raise CodeReviewInputError(f"{where}.file: must be a relative path inside the repository")
        line = f.get("line", 1)
        if isinstance(line, bool) or not isinstance(line, int) or line < 0:
            raise CodeReviewInputError(f"{where}.line: must be a non-negative integer")
        verdict = f.get("verdict")
        if verdict is not None and verdict not in _VERDICT_CONFIDENCE:
            raise CodeReviewInputError(f"{where}.verdict: must be CONFIRMED or PLAUSIBLE when present")
    return findings


def normalize(findings: list[dict], engine: str = "code-review") -> list[EvidenceRow]:
    if engine not in ENGINES:
        raise CodeReviewInputError(f"engine must be one of {ENGINES}")
    rows: list[EvidenceRow] = []
    seen: dict[tuple, int] = {}
    for f in findings:
        category = _slug(str(f.get("category") or "correctness"))
        line = int(f.get("line", 1))
        key = (f["file"], line, category)
        seen[key] = seen.get(key, 0) + 1
        suffix = "" if seen[key] == 1 else f"-{seen[key]}"
        evidence = str(f.get("failure_scenario") or f.get("short_summary") or f["summary"]).strip()
        rows.append(
            EvidenceRow(
                rule_id=f"{engine}/{category}{suffix}",
                file=f["file"],
                line=line,
                standard=category,
                confidence=_VERDICT_CONFIDENCE.get(f.get("verdict"), _DEFAULT_CONFIDENCE),
                evidence=evidence[:MAX_FIELD_CHARS],
                message=f["summary"].strip()[:MAX_FIELD_CHARS],
            )
        )
    return rows


def load(path: Path, engine: str = "code-review") -> list[EvidenceRow]:
    """Read, validate and normalize a findings file. Raises CodeReviewInputError
    or json.JSONDecodeError on bad input."""
    obj = json.loads(path.read_text(encoding="utf-8"))
    return normalize(validate(obj), engine)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="normalize /code-review findings into evidence rows.")
    parser.add_argument("findings", type=Path, help="JSON file of /code-review findings")
    parser.add_argument("--engine", choices=ENGINES, default="code-review",
                        help="which engine produced the findings (default: code-review)")
    parser.add_argument("--out", type=Path, default=None, help="write evidence rows here (default: stdout)")
    args = parser.parse_args(argv)

    if not args.findings.is_file():
        print(f"code-review adapter: findings not found: {args.findings}", file=sys.stderr)
        return 2
    try:
        rows = load(args.findings, args.engine)
    except (json.JSONDecodeError, CodeReviewInputError) as e:
        print(f"code-review adapter: invalid findings: {e}", file=sys.stderr)
        return 1
    text = rows_to_json(rows)
    if args.out is not None:
        args.out.write_text(text, encoding="utf-8")
        print(f"code-review adapter: wrote {len(rows)} rows to {args.out}", file=sys.stderr)
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
