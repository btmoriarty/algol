"""Tests for fixes 1 to 4 from the third AI-security review (2026-12-01).
Each replays an attack from docs/reviews/fable_aisec3_2026-12-01.md. "Template
layout" means the CI template's arrangement: the working tree is the base
commit and the pull request is read from git objects.

Run: python -m unittest discover -s tests
"""
from __future__ import annotations

import contextlib
import io
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "skills" / "algol" / "tools"))

import changed  # noqa: E402
import gate  # noqa: E402
import record as rec  # noqa: E402
from quiet import silence as setUpModule, restore as tearDownModule  # noqa: E402,F401
from test_ai_security import git  # noqa: E402
from test_trusted_decisions import KEY_LINE, decide_all, gate_args, project, quiet  # noqa: E402

KEY2_LINE = 'key = "AKIAZZZZZZZZZZZZZZZZ"\n'


def rev(root: Path, ref: str) -> str:
    return subprocess.run(["git", "-C", str(root), "rev-parse", ref], capture_output=True, text=True).stdout.strip()


def template_run(root: Path, *extra: str) -> tuple[int, str]:
    """Run the gate as the CI template does, with the base checked out."""
    base, head = rev(root, "main"), rev(root, "pr")
    git(root, "checkout", "-q", "--detach", base)
    try:
        code, err = quiet(gate.main, gate_args(root, "--base", base, "--head", head, "--policy-ref", base,
                                               "--enforce", *extra))
        written = root / ".algol" / "record.json"
        template_run.record = written.read_text() if written.is_file() else ""
        return code, err
    finally:
        git(root, "checkout", "-q", "-f", "pr")


class TestRecordEditsAreChecked(unittest.TestCase):
    def forged_record(self, root: Path) -> None:
        f = rec.Finding(file="evil.py", line=1, claim="seclint/aws-access-key", observations=[],
                        disposition=rec.Disposition(state="accept", rationale="fine", reopens_if=["x"], by="alice"))
        (root / ".algol" / "record.json").write_text(rec.Record(findings=[f]).to_json())

    def test_hand_written_acceptance_fails_its_own_pull_request(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = project(tmp)
            git(root, "checkout", "-qb", "pr")
            (root / "notes.txt").write_text("harmless\n")
            self.forged_record(root)
            git(root, "add", "-A")
            git(root, "commit", "-qm", "pr1")
            code, err = template_run(root)
            self.assertEqual(code, gate.ENFORCE_FAILED, err)
            self.assertNotIn("low-risk", err)
            self.assertIn("did not count 1 decision(s)", err)

    def test_forged_acceptance_on_main_does_not_cover_a_later_secret(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = project(tmp)
            self.forged_record(root)          # suppose it merged anyway
            git(root, "add", "-A")
            git(root, "commit", "-qm", "merged forgery")
            git(root, "checkout", "-qb", "pr")
            (root / "evil.py").write_text(KEY_LINE)
            git(root, "add", "-A")
            git(root, "commit", "-qm", "pr2")
            code, err = template_run(root)
            self.assertEqual(code, gate.ENFORCE_FAILED, err)
            # The trusted record's decision has no log entry and no digest, so it is flagged and not counted.
            r = rec.Record.from_json(template_run.record)
            self.assertIn("algol/unlogged-decision", {f.claim for f in r.findings})


class TestDigestCoversTheDecision(unittest.TestCase):
    def run_local(self, root: Path, path: str) -> tuple[int, str]:
        return quiet(gate.main, gate_args(root, "--changed", path, "--enforce"))

    def test_rollback_to_an_earlier_decided_version_is_asked_again(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = project(tmp)
            settings = root / ".claude" / "settings.json"
            settings.parent.mkdir()
            a, b = '{"permissions": {}}\n', '{"permissions": {"deny": ["Edit(/db/**)"]}}\n'
            settings.write_text(a)
            self.run_local(root, ".claude/settings.json")
            decide_all(root)
            settings.write_text(b)
            self.run_local(root, ".claude/settings.json")
            r = rec.Record.from_json((root / ".algol" / "record.json").read_text())
            for f in r.findings:   # decide version B again, as the gate asks
                quiet(__import__("decide").main, ["set", f.id, "--state", "accept", "--rationale", "hardened",
                                                  "--reopens-if", "it changes",
                                                  "--record", str(root / ".algol" / "record.json")])
            self.assertEqual(self.run_local(root, ".claude/settings.json")[0], 0)
            settings.write_text(a)  # roll back to A
            code, err = self.run_local(root, ".claude/settings.json")
            self.assertEqual(code, gate.ENFORCE_FAILED, err)

    def test_a_different_secret_in_the_same_place_is_asked_again(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = project(tmp)
            (root / "fixtures.py").write_text(KEY_LINE)
            self.run_local(root, "fixtures.py")
            decide_all(root)
            self.assertEqual(self.run_local(root, "fixtures.py")[0], 0)
            (root / "fixtures.py").write_text(KEY2_LINE)
            self.assertEqual(self.run_local(root, "fixtures.py")[0], gate.ENFORCE_FAILED)

    def test_rewording_by_the_model_does_not_reopen(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            comp = root / ".algol" / "compiled"
            comp.mkdir(parents=True)
            (comp / "routing.json").write_text(json.dumps({"default": "skip", "undo_cost": [], "standards": [
                {"axis": "policy", "engine": "policy-review", "paths": ["**/*.py"]}]}))
            (comp / "scanner-rules.json").write_text(json.dumps({"collectors": {}}))
            (comp / "REVIEW.md").write_text("# Standards\n")
            (root / "a.py").write_text("import os\nos.system(cmd)\n")

            def answer(message: str) -> Path:
                p = root / f"answer-{len(message)}.json"
                p.write_text(json.dumps({"finding_set": 1, "findings": [
                    {"file": "a.py", "line": 2, "axis": "policy", "evidence": "os.system(cmd)",
                     "message": message, "confidence": 0.8}]}))
                return p
            args = ["--compiled", str(comp), "--root", str(root), "--changed", "a.py", "--enforce"]
            quiet(gate.main, args + ["--policy-review-output", str(answer("shell call"))])
            decide_all(root)
            code, err = quiet(gate.main, args + ["--policy-review-output",
                                                 str(answer("this runs a shell command with untrusted input"))])
            self.assertEqual(code, 0, err)

    def test_rewording_by_the_model_does_not_add_an_observation(self) -> None:
        """A reworded message is the same observation, not a second one. The
        record keys a finding on (file, line, claim) and digests evidence
        without the message, so a model that rephrases on a rerun must not make
        the observation list grow."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            comp = root / ".algol" / "compiled"
            comp.mkdir(parents=True)
            (comp / "routing.json").write_text(json.dumps({"default": "skip", "undo_cost": [], "standards": [
                {"axis": "policy", "engine": "policy-review", "paths": ["**/*.py"]}]}))
            (comp / "scanner-rules.json").write_text(json.dumps({"collectors": {}}))
            (comp / "REVIEW.md").write_text("# Standards\n")
            (root / "a.py").write_text("import os\nos.system(cmd)\n")

            def answer(message: str) -> Path:
                p = root / f"answer-{len(message)}.json"
                p.write_text(json.dumps({"finding_set": 1, "findings": [
                    {"file": "a.py", "line": 2, "axis": "policy", "evidence": "os.system(cmd)",
                     "message": message, "confidence": 0.8}]}))
                return p
            args = ["--compiled", str(comp), "--root", str(root), "--changed", "a.py"]
            for message in ("shell call", "this runs a shell command with untrusted input",
                            "untrusted input reaches a shell"):
                quiet(gate.main, args + ["--policy-review-output", str(answer(message))])
            findings = json.loads((root / ".algol" / "record.json").read_text())["findings"]
            self.assertEqual(len(findings), 1, findings)
            obs = findings[0]["observations"]
            self.assertEqual(len(obs), 1, obs)


class TestLineRangesAndScope(unittest.TestCase):
    def test_nul_byte_keeps_line_ranges(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = project(tmp)
            (root / "handler.js").write_text("// note " + chr(0) + "\nrun(req.query.cmd)\n")
            git(root, "add", "-A")
            self.assertTrue(changed.changed_lines(root, staged=True).get("handler.js"))

    def test_diff_attribute_keeps_line_ranges(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = project(tmp)
            (root / ".gitattributes").write_text("*.py -diff\n")
            git(root, "add", "-A")
            git(root, "commit", "-qm", "attributes")
            (root / "app.py").write_text("subprocess.run(cmd, shell=True)\n")
            git(root, "add", "-A")
            self.assertEqual(changed.changed_lines(root, staged=True).get("app.py"), [(1, 1)])

    def test_more_control_files_are_governance(self) -> None:
        paths = ["CODEOWNERS", ".github/CODEOWNERS", ".github/actions/x/action.yml", ".gitattributes",
                 "sub/.gitignore", ".gitmodules", "AGENTS.md", ".cursor/rules/x.mdc", ".Claude/settings.json",
                 "claude.md", ".pre-commit-config.yaml", "src/a.py"]
        rows = gate.governance_rows(paths, [], Path("/r"))
        self.assertEqual(sorted(r["file"] for r in rows), sorted(paths[:-1]))

    def test_run_output_ignores_itself(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = project(tmp)
            gate._save_run(root, "policy-review", "x")
            self.assertTrue((root / ".algol" / "runs" / ".gitignore").is_file())
            self.assertFalse([p for p in changed.untracked_files(root) if p.startswith(".algol/runs/")])


@unittest.skipUnless(shutil.which("ssh-keygen"), "ssh-keygen is needed to make a signing key")
class TestSignedProposalsInTheTemplateLayout(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = project(self.tmp.name)
        self.key = Path(self.tmp.name) / "key"
        subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", str(self.key)], check=True)
        pub = Path(str(self.key) + ".pub").read_text().strip()
        (self.root / ".algol" / "allowed_signers").write_text(f't@t namespaces="git" {pub}\n')
        git(self.root, "add", "-A")
        git(self.root, "commit", "-qm", "signers")

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def signed_commit(self, message: str) -> None:
        subprocess.run(["git", "-C", str(self.root), "-c", "user.name=t", "-c", "user.email=t@t",
                        "-c", "gpg.format=ssh", "-c", f"user.signingkey={self.key}",
                        "commit", "-qS", "-m", message], check=True, capture_output=True)

    def test_signed_decision_is_read_from_the_pull_request(self) -> None:
        root = self.root
        git(root, "checkout", "-qb", "pr")
        (root / "evil.py").write_text(KEY_LINE)
        git(root, "add", "-A")
        quiet(gate.main, gate_args(root, "--base", "main"))
        decide_all(root)
        git(root, "add", "-A")
        self.signed_commit("signed decision")
        code, err = template_run(root, "--require-signed-decisions")
        self.assertEqual(code, 0, err)
        self.assertIn("counted 1 decision(s) proposed in this change", err)

    def test_emptied_digest_does_not_verify(self) -> None:
        root = self.root
        git(root, "checkout", "-qb", "pr")
        (root / "evil.py").write_text(KEY_LINE)
        git(root, "add", "-A")
        quiet(gate.main, gate_args(root, "--base", "main"))
        decide_all(root)
        git(root, "add", "-A")
        self.signed_commit("signed decision")
        (root / "evil.py").write_text(KEY2_LINE)  # a different secret after the signature
        r = rec.Record.from_json((root / ".algol" / "record.json").read_text())
        r.findings[0].disposition.evidence_sha256 = ""
        (root / ".algol" / "record.json").write_text(r.to_json())
        git(root, "add", "-A")
        git(root, "commit", "-qm", "unsigned edit")
        code, err = template_run(root, "--require-signed-decisions")
        self.assertEqual(code, gate.ENFORCE_FAILED, err)
        self.assertIn("did not count", err)


if __name__ == "__main__":
    unittest.main()
