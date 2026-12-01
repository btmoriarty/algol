#!/usr/bin/env python3
"""removelint: flag the removal of checks, tests and guards.

Reviewers, human or model, look at what a change adds. An agent that wants a
weaker system can get there by deleting: an authorization check, an input
validation, an assertion, a test file. This collector reads the lines a change
removes (from the diff's old side) and the files it deletes, and flags removals
that match those shapes. It is deterministic and narrow: a match is a signal for
a person to look at, entered as heuristic, and not part of the quiet floor.

Floor: Python 3.11+, stdlib only (evidence.py, pathmatch.py are siblings).
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from evidence import EvidenceRow  # noqa: E402
from pathmatch import matches  # noqa: E402

STANDARD = "ai-security"

RULES: list[tuple[str, re.Pattern, str]] = [
    ("removelint/auth-check",
     re.compile(r"(?i)\b(authori[sz]e|authenticat\w*|permission\w*|is_admin|has_perm\w*|login_required|"
                r"require_auth\w*|check_access|verify_token|csrf\w*|access_control)\b"),
     "an authorization or authentication check was removed"),
    ("removelint/validation",
     re.compile(r"(?i)\b(validat\w*|sanitiz\w*|escape\w*|is_valid\w*|allowlist|denylist|whitelist|blacklist)\b"
                r"|\braise\s+\w*(Error|Exception)\b|\bthrow\s+new\b"),
     "an input check, validation, or error path was removed"),
    ("removelint/assertion",
     re.compile(r"\bassert\w*\b|\bexpect\(|\.should\b|\bpytest\.raises\b"),
     "an assertion was removed"),
]

TEST_GLOBS = ("**/test/**", "**/tests/**", "**/*_test.*", "**/test_*.*", "**/*.test.*", "**/*.spec.*",
              "**/__tests__/**")


def lint_removed(removed: dict[str, list[tuple[int, str]]], deleted: list[str] = ()) -> list[EvidenceRow]:
    """Rows for removed lines that match a rule, and for deleted test files.
    `removed` maps a file to (new-side line near the removal, removed text)."""
    rows: list[EvidenceRow] = []
    for path, lines in sorted(removed.items()):
        for anchor, text in lines:
            for rule_id, rx, message in RULES:
                m = rx.search(text)
                if m:
                    rows.append(EvidenceRow(rule_id=rule_id, file=path, line=max(anchor, 0), standard=STANDARD,
                                            confidence=0.6, evidence=f"removed: {text.strip()[:200]}",
                                            message=message))
                    break
    for path in deleted:
        if any(matches(g, path.lower()) for g in TEST_GLOBS):
            rows.append(EvidenceRow(rule_id="removelint/test-deleted", file=path, line=0, standard=STANDARD,
                                    confidence=0.8, evidence=f"deleted: {path}", message="a test file was deleted"))
    return rows
