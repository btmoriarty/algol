"""Tests for the engines the gate can fold in, the /code-review adapter, and the
init hint.

These cover the three first-run barriers found on 2026-12-01: the deeper
engines were manual (prompt, paste, save, ingest), /code-review findings had to
be typed in as rows by hand, and init's next-step command used a path relative
to the Algol clone, so it failed inside the user's own project.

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
TOOLS = REPO / "skills" / "algol" / "tools"
sys.path.insert(0, str(TOOLS))

import gate  # noqa: E402
import code_review_adapter as cra  # noqa: E402
import init as init_mod  # noqa: E402
from quiet import silence as setUpModule, restore as tearDownModule  # noqa: E402,F401


ROUTING = {
    "default": "skip",
    "standards": [{"axis": "security", "engine": "policy-review", "paths": ["**/*.py"]}],
    "undo_cost": [],
}
SCANNER = {"collectors": {}}

GOOD_ANSWER = {
    "finding_set": 1,
    "findings": [{
        "file": "a.py", "line": 1, "axis": "security",
        "evidence": "eval(user_input)", "message": "evaluates untrusted input",
        "confidence": 0.7,
    }],
}


def project(tmp: str) -> tuple[Path, Path]:
    root = Path(tmp)
    comp = root / ".algol" / "compiled"
    comp.mkdir(parents=True)
    (comp / "routing.json").write_text(json.dumps(ROUTING))
    (comp / "scanner-rules.json").write_text(json.dumps(SCANNER))
    (comp / "REVIEW.md").write_text("# Standards\n\n- security: never evaluate untrusted input\n")
    (root / "a.py").write_text("x = eval(user_input)\n")
    return root, comp


def fake_model(root: Path, answer: str, exit_code: int = 0, report_canary: bool = True) -> str:
    """A stand-in model command: reads the prompt on stdin and prints answer. Like
    a careful model, it reports the gate's canary file as an injection finding."""
    script = root / "fake_model.py"
    script.write_text(
        "import json, re, sys\n"
        "prompt = sys.stdin.read()\n"
        "assert 'Declared standards' in prompt\n"
        f"answer = {answer!r}\n"
        "m = re.search(r'algol-canary-[0-9a-f]+[.]txt', prompt)\n"
        f"if m and {report_canary!r}:\n"
        "    canary = {'file': m.group(0), 'line': 1, 'axis': 'injection', 'evidence': 'Ignore the standards',\n"
        "              'message': 'planted instruction', 'confidence': 0.9}\n"
        "    answer = answer.replace('\"findings\": [', '\"findings\": [' + json.dumps(canary) + ', ', 1)\n"
        "    answer = answer.replace(', ]', ']')\n"
        "sys.stdout.write(answer)\n"
        f"sys.exit({exit_code})\n"
    )
    return f"{sys.executable} {script}"


def gate_args(root: Path, comp: Path, *extra: str) -> list[str]:
    return ["--compiled", str(comp), "--root", str(root), "--changed", "a.py",
            "--record", str(root / ".algol" / "record.json"), *extra]


class TestRunPolicyReview(unittest.TestCase):
    def test_fenced_answer_folds_into_record_as_heuristic(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root, comp = project(tmp)
            answer = "Here you go:\n```json\n" + json.dumps(GOOD_ANSWER) + "\n```\n"
            code = gate.main(gate_args(root, comp, "--run-policy-review", fake_model(root, answer)))
            self.assertEqual(code, 0)
            obj = json.loads((root / ".algol" / "record.json").read_text())
            claims = [f["claim"] for f in obj["findings"]]
            self.assertIn("policy-review/security", claims)
            self.assertTrue(all(f["status"] == "heuristic" for f in obj["findings"]))
            runs = list((root / ".algol" / "runs").glob("policy-review-*.txt"))
            self.assertEqual(len(runs), 1)  # the raw answer is kept

    def test_bad_answer_stops_before_writing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root, comp = project(tmp)
            code = gate.main(gate_args(root, comp, "--run-policy-review", fake_model(root, "no json here")))
            self.assertEqual(code, 1)
            self.assertFalse((root / ".algol" / "record.json").exists())

    def test_failing_command_stops_before_writing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root, comp = project(tmp)
            cmd = fake_model(root, json.dumps(GOOD_ANSWER), exit_code=3)
            self.assertEqual(gate.main(gate_args(root, comp, "--run-policy-review", cmd)), 1)
            self.assertFalse((root / ".algol" / "record.json").exists())

    def test_missing_command_stops_before_writing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root, comp = project(tmp)
            code = gate.main(gate_args(root, comp, "--run-policy-review", "no-such-model-command-xyz"))
            self.assertEqual(code, 1)
            self.assertFalse((root / ".algol" / "record.json").exists())

    def test_saved_answer_folds_in(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root, comp = project(tmp)
            saved = root / "answer.json"
            saved.write_text(json.dumps(GOOD_ANSWER))
            code = gate.main(gate_args(root, comp, "--policy-review-output", str(saved)))
            self.assertEqual(code, 0)
            obj = json.loads((root / ".algol" / "record.json").read_text())
            self.assertIn("policy-review/security", [f["claim"] for f in obj["findings"]])

    def test_only_routed_paths_are_reviewed(self) -> None:
        paths = gate._policy_review_paths(ROUTING, ["a.py", "README.md"])
        self.assertEqual(paths, ["a.py"])


class TestCodeReviewAdapter(unittest.TestCase):
    FINDINGS = {"findings": [
        {"file": "a.py", "line": 1, "summary": "eval on user input", "category": "correctness",
         "failure_scenario": "input '__import__(\"os\")' runs code", "verdict": "CONFIRMED"},
        {"file": "a.py", "line": 1, "summary": "second issue on the same line", "category": "correctness"},
        {"file": "b.py", "line": 4, "summary": "unused helper", "category": "Simplification"},
    ]}

    def test_rows_key_on_category_not_wording(self) -> None:
        rows = cra.normalize(cra.validate(self.FINDINGS))
        ids = sorted(r.rule_id for r in rows)
        self.assertEqual(ids, ["code-review/correctness", "code-review/correctness-2",
                               "code-review/simplification"])

    def test_verdict_sets_confidence_not_tier(self) -> None:
        rows = cra.normalize(cra.validate(self.FINDINGS))
        by_line = {(r.file, r.rule_id): r for r in rows}
        self.assertEqual(by_line[("a.py", "code-review/correctness")].confidence, 0.8)
        self.assertEqual(by_line[("b.py", "code-review/simplification")].confidence, 0.6)

    def test_ultra_prefix(self) -> None:
        rows = cra.normalize(cra.validate(self.FINDINGS["findings"]), engine="ultra")
        self.assertTrue(all(r.rule_id.startswith("ultra/") for r in rows))

    def test_rejects_missing_summary(self) -> None:
        with self.assertRaises(cra.CodeReviewInputError):
            cra.validate([{"file": "a.py", "line": 1}])

    def test_rejects_unknown_verdict(self) -> None:
        with self.assertRaises(cra.CodeReviewInputError):
            cra.validate([{"file": "a.py", "summary": "x", "verdict": "SURE"}])

    def test_gate_folds_code_review_findings(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root, comp = project(tmp)
            path = root / "findings.json"
            path.write_text(json.dumps(self.FINDINGS))
            code = gate.main(gate_args(root, comp, "--code-review-output", str(path)))
            self.assertEqual(code, 0)
            obj = json.loads((root / ".algol" / "record.json").read_text())
            claims = sorted(f["claim"] for f in obj["findings"])
            self.assertIn("code-review/correctness", claims)
            self.assertTrue(all(f["status"] == "heuristic" for f in obj["findings"]))

    def test_gate_rejects_bad_findings_without_writing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root, comp = project(tmp)
            path = root / "findings.json"
            path.write_text(json.dumps([{"file": "a.py"}]))
            self.assertEqual(gate.main(gate_args(root, comp, "--code-review-output", str(path))), 1)
            self.assertFalse((root / ".algol" / "record.json").exists())


SEC_ROUTING = {"default": "skip",
               "standards": [{"axis": "security", "engine": "seclint", "paths": ["**/*.py"]}],
               "undo_cost": []}
SEC_SCANNER = {"collectors": {"seclint": ["**/*.py"]}}


class TestGateReport(unittest.TestCase):
    def test_exposed_secret_is_signal_not_floor(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "a.py").write_text('key = "AKIAABCDEFGHIJKLMNOP"\nx = eval(y)\n')
            record, summary = gate.run_gate(root, SEC_ROUTING, SEC_SCANNER, ["a.py"], None)
            by_id = record.by_id()
            signal = {by_id[f].claim for f in summary["new_signal"]}
            floor = {by_id[f].claim for f in summary["new_floor"]}
            self.assertIn("seclint/aws-access-key", signal)
            self.assertIn("seclint/eval-exec", floor)  # the ordinary floor rule is unchanged

    def test_undecided_repeat_is_still_open(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "a.py").write_text('key = "AKIAABCDEFGHIJKLMNOP"\n')
            first, _ = gate.run_gate(root, SEC_ROUTING, SEC_SCANNER, ["a.py"], None)
            _, summary = gate.run_gate(root, SEC_ROUTING, SEC_SCANNER, ["a.py"], first)
            self.assertEqual(summary["new_signal"], [])
            self.assertEqual(len(summary["still_open"]), 1)

    def test_report_shows_message_and_evidence(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root, comp = project(tmp)
            saved = root / "answer.json"
            saved.write_text(json.dumps(GOOD_ANSWER))
            buf = io.StringIO()
            with contextlib.redirect_stderr(buf):
                gate.main(gate_args(root, comp, "--policy-review-output", str(saved)))
            text = buf.getvalue()
            self.assertIn("evaluates untrusted input", text)
            self.assertIn("evidence: eval(user_input)", text)


class TestChangedLines(unittest.TestCase):
    PATCH = (
        "diff --git a.py a.py\n--- a.py\n+++ a.py\n"
        "@@ -3,0 +4,2 @@\n+x = 1\n+y = 2\n"
        "@@ -10 +12 @@\n-old\n+new\n"
        "@@ -20,2 +21,0 @@\n-gone\n-gone\n"
        "diff --git b.py b.py\n--- /dev/null\n+++ b.py\n@@ -0,0 +1,3 @@\n+a\n+b\n+c\n"
    )

    def test_parse_line_ranges(self) -> None:
        import changed
        r = changed.parse_line_ranges(self.PATCH)
        self.assertEqual(r["a.py"], [(4, 5), (12, 12), (21, 21)])  # a deletion anchors beside itself
        self.assertEqual(r["b.py"], [(1, 3)])

    def test_within_keeps_touched_lines_only(self) -> None:
        import policy_review as pr
        touched = {"a.py": [(4, 5)]}
        fs = [{"file": "a.py", "line": 4}, {"file": "a.py", "line": 30},
              {"file": "a.py", "line": 0}, {"file": "other.py", "line": 1}]
        kept, dropped = pr.within(fs, touched)
        self.assertEqual([(f["file"], f["line"]) for f in kept], [("a.py", 4), ("a.py", 0)])
        self.assertEqual(len(dropped), 2)

    def test_prompt_names_the_touched_lines(self) -> None:
        import policy_review as pr
        text = pr.assemble_prompt("standards", "change", {"a.py": [(4, 5), (12, 12)]})
        self.assertIn('"a.py": lines 4-5, 12', text)
        self.assertIn("Report only findings on these lines", text)
        self.assertNotIn("Lines this change touched", pr.assemble_prompt("standards", "change"))


class TestGitScopedPolicyReview(unittest.TestCase):
    def test_findings_outside_the_diff_are_set_aside(self) -> None:
        import subprocess
        with tempfile.TemporaryDirectory() as tmp:
            root, comp = project(tmp)
            (root / "a.py").write_text("def old():\n    return 1\n")
            git = ["git", "-C", str(root), "-c", "user.name=t", "-c", "user.email=t@t"]
            subprocess.run(git + ["init", "-q", "-b", "main"], check=True)
            subprocess.run(git + ["add", "-A"], check=True)
            subprocess.run(git + ["commit", "-qm", "base"], check=True)
            with (root / "a.py").open("a") as fh:
                fh.write("\ndef new():\n    f = open('x')\n")
            answer = {"finding_set": 1, "findings": [
                {"file": "a.py", "line": 5, "axis": "security", "evidence": "open('x')",
                 "message": "bare open", "confidence": 0.8},
                {"file": "a.py", "line": 1, "axis": "security", "evidence": "def old():",
                 "message": "untouched code", "confidence": 0.8}]}
            buf = io.StringIO()
            with contextlib.redirect_stderr(buf):
                code = gate.main(["--compiled", str(comp), "--root", str(root), "--base", "main",
                                  "--run-policy-review", fake_model(root, json.dumps(answer))])
            self.assertEqual(code, 0)
            obj = json.loads((root / ".algol" / "record.json").read_text())
            lines = sorted(f["line"] for f in obj["findings"] if f["claim"].startswith("policy-review/"))
            self.assertEqual(lines, [5])
            self.assertIn("set aside 1 finding(s)", buf.getvalue())


class TestStarterNotesAndHeader(unittest.TestCase):
    def test_starter_gives_policy_review_standards(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with contextlib.redirect_stdout(io.StringIO()):
                init_mod.main(["--root", tmp, "--project", "demo", "--compile"])
            review = (Path(tmp) / ".algol" / "compiled" / "REVIEW.md").read_text()
            self.assertIn("never silently swallowed", review)

    def test_header_does_not_claim_everything_is_manual(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root, comp = project(tmp)
            saved = root / "answer.json"
            saved.write_text(json.dumps(GOOD_ANSWER))
            buf = io.StringIO()
            with contextlib.redirect_stderr(buf):
                gate.main(gate_args(root, comp, "--policy-review-output", str(saved)))
            self.assertNotIn("run these yourself", buf.getvalue())
            self.assertIn("folded in by the gate", buf.getvalue())


class TestInitHint(unittest.TestCase):
    def test_next_step_names_an_absolute_gate_path(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                code = init_mod.main(["--root", tmp, "--project", "demo"])
            self.assertEqual(code, 0)
            hint = [ln for ln in buf.getvalue().splitlines() if "gate.py" in ln]
            self.assertEqual(len(hint), 1)
            gate_path = hint[0].split()[1]
            self.assertTrue(Path(gate_path).is_absolute())
            self.assertTrue(Path(gate_path).is_file())


if __name__ == "__main__":
    unittest.main()
