"""Tests for decision engagement signals (2026-12-01).

Run: python -m unittest discover -s tests
"""
from __future__ import annotations

import contextlib
import io
import json
import random
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "skills" / "algol" / "tools"))

import engagement as eng  # noqa: E402
import gate  # noqa: E402
import record as rec  # noqa: E402
from quiet import silence as setUpModule, restore as tearDownModule  # noqa: E402,F401
from test_trusted_decisions import KEY_LINE, gate_args, project, quiet  # noqa: E402

T0 = datetime(2026, 12, 1, 12, 0, 0, tzinfo=timezone.utc)


def ev(fid: str, seconds: int, state: str = "accept", by: str = "alice", rationale: str = "looked at it carefully",
       claim: str = "seclint/aws-access-key", file: str = "a.py", line: int = 1) -> dict:
    return {"event": "disposition", "at": (T0 + timedelta(seconds=seconds)).isoformat(), "finding": fid,
            "file": file, "line": line, "claim": claim, "state": state, "by": by, "rationale": rationale}


class TestReport(unittest.TestCase):
    def test_bursts_reuse_short_rationales_and_dwell(self) -> None:
        events = [ev("f1", 0, rationale="ok"), ev("f2", 10, rationale="ok"), ev("f3", 20, rationale="ok"),
                  ev("f4", 900, state="suppress", by="bob", rationale="false positive, the line has no key")]
        shown = [{"at": T0.isoformat(), "finding": "f1"}, {"at": (T0 + timedelta(seconds=800)).isoformat(),
                                                          "finding": "f4"}]
        r = eng.report(events, shown, canaries=[])
        self.assertEqual(r["alice"]["in_bursts"], 3)
        self.assertEqual(r["alice"]["reused_rationale"], 3)
        self.assertEqual(r["alice"]["short_rationale"], 3)
        self.assertEqual(r["alice"]["acceptance_rate"], 1.0)
        self.assertEqual(r["alice"]["median_dwell_seconds"], 0.0)
        self.assertEqual(r["bob"]["median_dwell_seconds"], 100.0)
        self.assertEqual(r["bob"]["in_bursts"], 0)

    def test_canary_outcomes(self) -> None:
        events = [ev("c1", 0, state="accept"), ev("c2", 100, state="suppress", by="bob")]
        r = eng.report(events, [], canaries=["c1", "c2"])
        self.assertEqual(r["alice"]["canaries_accepted"], 1)
        self.assertEqual(r["bob"]["canaries_suppressed"], 1)


class TestSeed(unittest.TestCase):
    def test_canary_names_a_real_line_and_looks_like_seclint(self) -> None:
        f = rec.Finding(file="a.py", line=3, claim="seclint/eval-exec", observations=[
            rec.Observation(source="seclint", tier="heuristic", confidence=0.5, evidence="eval(")])
        r = rec.Record(findings=[f])
        planted = eng.seed(r, 1, random.Random(0))
        self.assertEqual(len(planted), 1)
        c = planted[0]
        self.assertEqual((c.file, c.line, c.claim), ("a.py", 3, "seclint/hardcoded-password"))
        self.assertEqual(c.observations[0].source, "seclint")
        self.assertTrue(c.current_digest)


class TestGateFlags(unittest.TestCase):
    def test_bulk_secret_decision_raises_a_second_look(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = project(tmp)
            for name in ("a.py", "b.py", "c.py"):
                (root / name).write_text(KEY_LINE)
            args = gate_args(root, "--changed", "a.py", "b.py", "c.py")
            quiet(gate.main, args)
            self.assertTrue((root / ".algol" / "runs" / "shown.jsonl").is_file())
            r = rec.Record.from_json((root / ".algol" / "record.json").read_text())
            import decide
            for f in r.findings:   # three secrets accepted within seconds of being shown
                quiet(decide.main, ["set", f.id, "--state", "accept", "--rationale", "fine", "--reopens-if", "x",
                                    "--by", "alice", "--record", str(root / ".algol" / "record.json")])
            code, _ = quiet(gate.main, args + ["--enforce"])
            self.assertEqual(code, 0)  # without --engagement the decisions stand
            code, err = quiet(gate.main, args + ["--engagement", "--enforce"])
            self.assertEqual(code, gate.ENFORCE_FAILED, err)
            self.assertIn("algol/engagement", err)
            # A raised second look stays open until someone decides it.
            self.assertEqual(quiet(gate.main, args + ["--enforce"])[0], gate.ENFORCE_FAILED)


if __name__ == "__main__":
    unittest.main()
