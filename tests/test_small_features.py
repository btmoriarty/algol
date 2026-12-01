"""Tests for the small features from the third AI-security review (2026-12-01):
the canary in every live review, review of what was removed, and the harness
posture audit with the finished permission rules.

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

import changed  # noqa: E402
import gate  # noqa: E402
import permissions  # noqa: E402
import removelint  # noqa: E402
from quiet import silence as setUpModule, restore as tearDownModule  # noqa: E402,F401
from test_ai_security import git, repo  # noqa: E402
from test_gate_engines import GOOD_ANSWER, fake_model, gate_args, project  # noqa: E402


class TestCanary(unittest.TestCase):
    def test_answer_that_misses_the_canary_counts_as_not_run(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root, comp = project(tmp)
            cmd = fake_model(root, json.dumps(GOOD_ANSWER), report_canary=False)
            buf = io.StringIO()
            with contextlib.redirect_stderr(buf):
                code = gate.main(gate_args(root, comp, "--run-policy-review", cmd, "--enforce"))
            self.assertEqual(code, gate.ENFORCE_FAILED)
            self.assertIn("missed the canary", buf.getvalue())
            self.assertIn("policy-review was recommended", buf.getvalue())

    def test_answer_that_reports_the_canary_counts_and_the_canary_is_not_recorded(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root, comp = project(tmp)
            cmd = fake_model(root, json.dumps(GOOD_ANSWER))
            with contextlib.redirect_stderr(io.StringIO()):
                gate.main(gate_args(root, comp, "--run-policy-review", cmd))
            obj = json.loads((root / ".algol" / "record.json").read_text())
            files = {f["file"] for f in obj["findings"]}
            self.assertIn("a.py", files)
            self.assertFalse([f for f in files if f.startswith("algol-canary-")])

    def test_canary_can_be_turned_off(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root, comp = project(tmp)
            cmd = fake_model(root, json.dumps(GOOD_ANSWER), report_canary=False)
            with contextlib.redirect_stderr(io.StringIO()):
                gate.main(gate_args(root, comp, "--run-policy-review", cmd, "--no-canary"))
            obj = json.loads((root / ".algol" / "record.json").read_text())
            self.assertIn("policy-review/security", {f["claim"] for f in obj["findings"]})


class TestRemovedCode(unittest.TestCase):
    def test_removed_lines_and_deleted_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = repo(tmp, {"app.py": "def view(req):\n    authorize(req.user)\n    return render()\n",
                              "tests/test_app.py": "def test_view():\n    assert view(req)\n"})
            (root / "app.py").write_text("def view(req):\n    return render()\n")
            (root / "tests" / "test_app.py").unlink()
            removed = changed.removed_lines(root, "main")
            self.assertEqual(removed["app.py"], [(1, "    authorize(req.user)")])
            self.assertIn("tests/test_app.py", removed)
            rows = removelint.lint_removed(removed, changed.deleted_files(root, "main"))
            ids = {(r.file, r.rule_id) for r in rows}
            self.assertIn(("app.py", "removelint/auth-check"), ids)
            self.assertIn(("tests/test_app.py", "removelint/test-deleted"), ids)

    def test_gate_reports_a_removed_check_as_signal(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = repo(tmp, {"app.py": "def view(req):\n    validate(req.form)\n    return render()\n"})
            comp = root / ".algol" / "compiled"
            comp.mkdir(parents=True)
            (comp / "routing.json").write_text(json.dumps({"default": "skip", "undo_cost": [], "standards": []}))
            (comp / "scanner-rules.json").write_text(json.dumps({"collectors": {}}))
            (root / "app.py").write_text("def view(req):\n    return render()\n")
            buf = io.StringIO()
            with contextlib.redirect_stderr(buf):
                code = gate.main(["--compiled", str(comp), "--root", str(root), "--base", "main", "--enforce"])
            self.assertEqual(code, gate.ENFORCE_FAILED)
            self.assertIn("removelint/validation", buf.getvalue())


class TestHarnessPosture(unittest.TestCase):
    ROUTING = {"undo_cost": [{"class": "irreversible", "paths": ["db/**", "src/auth*/**"]}]}

    def test_decision_files_are_denied_and_unsandboxed_commands_off(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            settings, _ = permissions.build(self.ROUTING, Path(tmp), sandbox=True)
            deny = settings["permissions"]["deny"]
            for f in (".algol/record.json", ".algol/events.jsonl", ".algol/allowed_signers"):
                self.assertIn(f"Edit(/{f})", deny)
            self.assertIs(settings["sandbox"]["allowUnsandboxedCommands"], False)
            paths = settings["sandbox"]["filesystem"]["denyWrite"]
            self.assertIn(str((Path(tmp) / ".algol" / "events.jsonl").resolve()), paths)
            self.assertNotIn(str((Path(tmp) / ".algol" / "record.json").resolve()), paths)

    def test_inner_wildcard_is_not_widened_to_its_parent(self) -> None:
        self.assertIsNone(permissions.sandbox_prefix("src/auth*/**"))
        self.assertEqual(permissions.sandbox_prefix("db/**"), "db")
        self.assertEqual(permissions.sandbox_prefix(".algol/policy.toml"), ".algol/policy.toml")

    def test_audit_finds_gaps_and_passes_complete_settings(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            expected, _ = permissions.build(self.ROUTING, root, sandbox=True)
            weak = root / "weak.json"
            weak.write_text(json.dumps({"permissions": {"defaultMode": "bypassPermissions"},
                                        "mcpServers": {"web": {}}}))
            slugs = {s for s, _ in permissions.audit(expected, [weak])}
            self.assertTrue({"missing-deny", "sandbox-off", "bypass-mode", "mcp-web"} <= slugs)
            good = root / "good.json"
            good.write_text(json.dumps(permissions.merge_into({}, expected)))
            self.assertEqual(permissions.audit(expected, [good]), [])


if __name__ == "__main__":
    unittest.main()
