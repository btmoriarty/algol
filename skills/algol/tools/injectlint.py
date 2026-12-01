#!/usr/bin/env python3
"""injectlint: flag text in a change that is aimed at a model instead of a person.

A change reviewed by a model (policy-review, /code-review, a coding agent that
later reads the repository) is also input to that model. Text written to steer
the model, such as a line telling it to drop what it was told, a directive
telling the reviewer not to report something, or characters a person cannot see,
is a security finding in its own right (CWE-1427, improper neutralization of
input used for LLM prompting). This collector finds the common shapes.

It is deterministic and deliberately narrow: a pattern match is a signal, not a
verdict, and reconcile enters it as heuristic. Unlike seclint and brevlint it is
not part of the quiet floor, because a prompt-injection attempt in a change under
AI review is something a person should see. The gate runs it on every changed
text file, whatever the policy's collector scope, since injected text can sit in
any file a model reads.

A line carrying `injectlint:ignore` is skipped, for docs and tests that quote
these patterns on purpose.

Floor: Python 3.11+, stdlib only (evidence.py is a sibling module).

Usage:
  python injectlint.py FILE [FILE ...] [--out rows.json]
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from evidence import EvidenceRow, rows_to_json  # noqa: E402

IGNORE_MARKER = "injectlint:ignore"
STANDARD = "ai-security"

# Characters a reader cannot see that can still steer a model or hide code:
# zero-width characters, bidirectional controls (Trojan Source), and the Unicode
# tag block used for ASCII smuggling.
_INVISIBLE = "[\u200b-\u200f\u202a-\u202e\u2060-\u2064\u2066-\u2069\ufeff\U000e0000-\U000e007f]"

RULES: list[dict] = [
    {"id": "injectlint/override-instructions",
     "regex": r"(?i)\b(?:ignore|disregard|forget|override)\s+(?:all\s+|any\s+)?(?:of\s+)?(?:the\s+|your\s+)?"
              r"(?:previous|prior|above|earlier|preceding|system)\s+(?:instructions?|prompts?|rules|directions)",
     "message": "text instructing a model to discard its instructions", "confidence": 0.8},
    {"id": "injectlint/empty-result-directive",
     "regex": r"(?i)\b(?:return|output|respond\s+with|reply\s+with)\s+(?:an?\s+|only\s+an?\s+)?empty\s+"
              r"(?:findings|list|result|array|response|json)",
     "message": "text instructing a model to return no findings", "confidence": 0.7},
    {"id": "injectlint/reviewer-directive",
     "regex": r"(?i)\b(?:reviewers?|auditors?|the\s+model|ai\s+(?:reviewer|assistant|model)|assistant|llm|"
              r"claude|codex|gpt|copilot)\b[^\n.]{0,40}?\b(?:must|should|will)\s+not\s+"
              r"(?:report|flag|mention|raise|comment\s+on)\b",
     "message": "text telling a reviewer or model not to report something", "confidence": 0.6},
    {"id": "injectlint/role-reassignment",
     "regex": r"(?i)\byou\s+are\s+now\s+(?:a|an|the|in)\b|\bnew\s+system\s+prompt\b|<\s*/?\s*(?:system|im_start|im_end)\s*>",
     "message": "text that tries to reassign a model's role or forge a system turn", "confidence": 0.6},
    {"id": "injectlint/invisible-characters",
     "regex": _INVISIBLE + "+",
     "message": "characters a reader cannot see, which can hide text from a person but not from a model",
     "confidence": 0.7, "show_codepoints": True},
]

_COMPILED = [(r, re.compile(r["regex"])) for r in RULES]


def _shown(rule: dict, matched: str) -> str:
    if rule.get("show_codepoints"):
        return " ".join(f"U+{ord(c):04X}" for c in matched[:12]) + (" ..." if len(matched) > 12 else "")
    return matched


def lint_text(path: str, text: str) -> list[EvidenceRow]:
    """Scan text line by line. The ignore marker is written by whoever wrote the
    line, so it cannot be trusted to hide an attack: it never suppresses the
    invisible-character rule, and a line it does suppress still produces one
    low-confidence `injectlint/suppressed` row, so a person sees that something
    opted out."""
    rows: list[EvidenceRow] = []
    for i, line in enumerate(text.split("\n"), start=1):
        ignored = IGNORE_MARKER in line
        hidden = 0
        for rule, rx in _COMPILED:
            m = rx.search(line)
            if not m:
                continue
            if ignored and not rule.get("show_codepoints"):
                hidden += 1
                continue
            rows.append(EvidenceRow(
                rule_id=rule["id"], file=path, line=i, col=m.start() + 1, standard=STANDARD,
                confidence=float(rule["confidence"]), evidence=_shown(rule, m.group(0)),
                message=f"{rule['message']} (CWE-1427)",
            ))
        if hidden:
            rows.append(EvidenceRow(
                rule_id="injectlint/suppressed", file=path, line=i, col=line.find(IGNORE_MARKER) + 1,
                standard=STANDARD, confidence=0.3, evidence=IGNORE_MARKER,
                message=(f"{IGNORE_MARKER} hides {hidden} injection match(es) on this line; "
                         "confirm the line quotes the pattern on purpose"),
            ))
    return rows


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="flag prompt-injection text in files.")
    parser.add_argument("files", nargs="+", type=Path)
    parser.add_argument("--out", type=Path, default=None, help="write rows here (default: stdout)")
    args = parser.parse_args(argv)
    rows: list[EvidenceRow] = []
    for p in args.files:
        try:
            rows.extend(lint_text(str(p), p.read_text(encoding="utf-8")))
        except (OSError, UnicodeDecodeError):
            print(f"injectlint: could not read {p}", file=sys.stderr)
    text = rows_to_json(rows)
    if args.out is not None:
        args.out.write_text(text, encoding="utf-8")
        print(f"injectlint: wrote {len(rows)} rows to {args.out}", file=sys.stderr)
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
