"""Tests for group B (2026-12-01): --enforce, governance findings, the
decision-log check, and routing from a fresh compile of policy.toml.

Run: python -m unittest discover -s tests
"""
from __future__ import annotations

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "skills" / "algol" / "tools"))

import gate  # noqa: E402
import init as init_mod  # noqa: E402
import record as rec  # noqa: E402
from quiet import silence as setUpModule, restore as tearDownModule  # noqa: E402,F401
from test_ai_security import git, repo  # noqa: E402


def compiled_project(tmp: str, routing: dict) -> tuple[Path, Path]:
    root = Path(tmp)
    comp = root / ".algol" / "compiled"
    comp.mkdir(parents=True)
    (comp / "routing.json").write_text(json.dumps(routing))
    (comp / "scanner-rules.json").write_text(json.dumps({"collectors": {"seclint": ["**/*.py"]}}))
    (comp / "REVIEW.md").write_text("# Standards\n")
    return root, comp


def run(root: Path, comp: Path, *extra: str) -> tuple[int, str]:
    buf = io.StringIO()
    with contextlib.redirect_stderr(buf):
        code = gate.main(["--compiled", str(comp), "--root", str(root), "--changed", "a.py",
                          "--record", str(root / ".algol" / "record.json"), *extra])
    return code, buf.getvalue()


PR_ROUTING = {"default": "skip", "undo_cost": [],
              "standards": [{"axis": "policy", "engine": "policy-review", "paths": ["**/*.py"]}]}
SEC_ROUTING = {"default": "skip", "undo_cost": [],
               "standards": [{"axis": "security", "engine": "seclint", "paths": ["**/*.py"]}]}


class TestEnforce(unittest.TestCase):
    def test_unrun_engine_fails(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root, comp = compiled_project(tmp, PR_ROUTING)
            (root / "a.py").write_text("x = 1\n")
            code, out = run(root, comp, "--enforce")
            self.assertEqual(code, gate.ENFORCE_FAILED)
            self.assertIn("policy-review was recommended", out)

    def test_waiver_is_printed_and_accepted(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root, comp = compiled_project(tmp, PR_ROUTING)
            (root / "a.py").write_text("x = 1\n")
            code, out = run(root, comp, "--enforce", "--waive", "policy-review")
            self.assertEqual(code, 0)
            self.assertIn("policy-review waived by the operator", out)
            self.assertIn("enforce: pass", out)

    def test_undecided_signal_finding_fails_then_passes_once_decided(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root, comp = compiled_project(tmp, SEC_ROUTING)
            (root / "a.py").write_text('key = "AKIAABCDEFGHIJKLMNOP"\n')
            code, out = run(root, comp, "--enforce")
            self.assertEqual(code, gate.ENFORCE_FAILED)
            self.assertIn("need a decision", out)
            import decide
            r = rec.Record.from_json((root / ".algol" / "record.json").read_text())
            fid = r.findings[0].id
            with contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()):
                decide.main(["set", fid, "--state", "accept", "--rationale", "test key, rotated",
                             "--reopens-if", "the key is real", "--record", str(root / ".algol" / "record.json")])
            code, out = run(root, comp, "--enforce")
            self.assertEqual(code, 0, out)

    def test_without_enforce_the_exit_is_zero(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root, comp = compiled_project(tmp, PR_ROUTING)
            (root / "a.py").write_text("x = 1\n")
            self.assertEqual(run(root, comp)[0], 0)


class TestGovernance(unittest.TestCase):
    def test_policy_change_is_a_finding(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = repo(tmp, {"a.py": "x = 1\n"})
            with contextlib.redirect_stdout(io.StringIO()):
                init_mod.main(["--root", tmp, "--project", "demo", "--compile"])
            git(root, "add", "-A")
            git(root, "commit", "-qm", "algol")
            policy = root / ".algol" / "policy.toml"
            policy.write_text(policy.read_text().replace('paths = ["**"]', 'paths = ["nothing/**"]'))
            comp = root / ".algol" / "compiled"
            buf = io.StringIO()
            with contextlib.redirect_stderr(buf):
                code = gate.main(["--compiled", str(comp), "--root", str(root), "--base", "main", "--enforce"])
            self.assertEqual(code, gate.ENFORCE_FAILED)
            r = rec.Record.from_json((root / ".algol" / "record.json").read_text())
            self.assertIn("algol/governance-change", {f.claim for f in r.findings})
            # The edited policy was not recompiled, so the gate says so and routes from policy.toml.
            self.assertIn("compiled artifacts differ from policy.toml", buf.getvalue())

    def test_governance_globs_cover_hook_settings(self) -> None:
        rows = gate.governance_rows([".claude/settings.json", "src/a.py"], [".algol/policy.toml"], Path("/r"))
        self.assertEqual(sorted(r["file"] for r in rows), [".algol/policy.toml", ".claude/settings.json"])


class TestDecisionLog(unittest.TestCase):
    def test_decision_without_a_log_entry_is_a_finding(self) -> None:
        f = rec.Finding(file="a.py", line=1, claim="seclint/eval-exec", observations=[
            rec.Observation(source="seclint", tier="heuristic", confidence=1.0, evidence="eval(")])
        r = rec.Record(findings=[f])
        rec.set_disposition(r, f.id, "suppress", "looks fine", reopens_if=["never"], by="someone")
        with tempfile.TemporaryDirectory() as tmp:
            rows = gate.decision_log_rows(r, Path(tmp) / "events.jsonl")
            self.assertEqual([x["rule_id"] for x in rows], ["algol/unlogged-decision"])
            ev = {"finding": f.id, "file": f.file, "line": f.line, "claim": f.claim, "state": "suppress",
                  "evidence_sha256": f.disposition.evidence_sha256}
            (Path(tmp) / "events.jsonl").write_text(json.dumps(ev) + "\n")
            self.assertEqual(gate.decision_log_rows(r, Path(tmp) / "events.jsonl"), [])


class TestFreshCompile(unittest.TestCase):
    def test_hand_edited_routing_is_not_trusted(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with contextlib.redirect_stdout(io.StringIO()):
                init_mod.main(["--root", tmp, "--project", "demo", "--compile"])
            comp = Path(tmp) / ".algol" / "compiled"
            (comp / "routing.json").write_text(json.dumps({"default": "skip", "standards": [], "undo_cost": []}))
            fresh, drift = gate.fresh_compile(comp)
            self.assertEqual(drift, ["routing.json"])
            routing = json.loads((fresh / "routing.json").read_text())
            self.assertTrue(routing["standards"])

    def test_no_policy_means_no_fresh_compile(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(gate.fresh_compile(Path(tmp) / ".algol" / "compiled"), (None, []))


if __name__ == "__main__":
    unittest.main()
