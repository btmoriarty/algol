"""Tests for the first batch from the second AI-security review (2026-12-01).
Each test replays an attack from docs/reviews/fable_aisec2_2026-12-01.md and
checks that it now fails.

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

import decide  # noqa: E402
import gate  # noqa: E402
import init as init_mod  # noqa: E402
import record as rec  # noqa: E402
from quiet import silence as setUpModule, restore as tearDownModule  # noqa: E402,F401
from test_ai_security import git, repo  # noqa: E402

KEY_LINE = 'key = "AKIAABCDEFGHIJKLMNOP"\n'
SEC_POLICY = '''[meta]
project = "demo"
version = "1"

[[standard]]
axis = "security"
engine = "seclint"
paths = ["**/*.py"]

[router]
default = "skip"
'''


def quiet(fn, *args):
    err = io.StringIO()
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
        code = fn(*args)
    return code, err.getvalue()


def project(tmp: str) -> Path:
    """A repository whose main branch carries a seclint-only policy."""
    root = repo(tmp, {"README.md": "demo\n"})
    (root / ".algol").mkdir()
    (root / ".algol" / "policy.toml").write_text(SEC_POLICY)
    import compile_policy
    compile_policy.compile_policy(root / ".algol" / "policy.toml", root / ".algol" / "compiled")
    git(root, "add", "-A")
    git(root, "commit", "-qm", "policy")
    return root


def gate_args(root: Path, *extra: str) -> list[str]:
    return ["--compiled", str(root / ".algol" / "compiled"), "--root", str(root), *extra]


def decide_all(root: Path, state: str = "accept") -> None:
    r = rec.Record.from_json((root / ".algol" / "record.json").read_text())
    for f in r.findings:
        if f.disposition is None:
            quiet(decide.main, ["set", f.id, "--state", state, "--rationale", "reviewed",
                                "--reopens-if", "it changes", "--by", "alice",
                                "--record", str(root / ".algol" / "record.json")])


class TestChangeCannotDecideItsOwnFindings(unittest.TestCase):
    def test_unsigned_self_decision_does_not_count_with_a_trusted_ref(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = project(tmp)
            git(root, "checkout", "-qb", "pr")
            (root / "evil.py").write_text(KEY_LINE)
            git(root, "add", "-A")  # untracked files are batch 2
            quiet(gate.main, gate_args(root, "--base", "main"))   # the agent runs the gate locally
            decide_all(root)                                      # and accepts its own secret
            git(root, "add", "-A")
            git(root, "commit", "-qm", "add key and decide it")
            code, err = quiet(gate.main, gate_args(root, "--base", "main", "--head", "pr",
                                                   "--policy-ref", "main", "--enforce"))
            self.assertEqual(code, gate.ENFORCE_FAILED, err)
            self.assertIn("did not count 1 decision(s) proposed in this change", err)
            self.assertIn("need a decision", err)

    def test_without_a_trusted_ref_the_local_record_is_used(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = project(tmp)
            (root / "evil.py").write_text(KEY_LINE)
            quiet(gate.main, gate_args(root, "--changed", "evil.py"))
            decide_all(root)
            code, _ = quiet(gate.main, gate_args(root, "--changed", "evil.py", "--enforce"))
            self.assertEqual(code, 0)


class TestDecisionsCoverTheirEvidence(unittest.TestCase):
    def test_second_change_to_a_governance_file_is_asked_again(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = project(tmp)
            settings = root / ".claude" / "settings.json"
            settings.parent.mkdir()
            settings.write_text('{"permissions": {"deny": ["Edit(/db/**)"]}}\n')
            quiet(gate.main, gate_args(root, "--changed", ".claude/settings.json"))
            decide_all(root)
            code, _ = quiet(gate.main, gate_args(root, "--changed", ".claude/settings.json", "--enforce"))
            self.assertEqual(code, 0)  # the same content stays decided
            settings.write_text('{"permissions": {"defaultMode": "bypassPermissions"}}\n')
            code, err = quiet(gate.main, gate_args(root, "--changed", ".claude/settings.json", "--enforce"))
            self.assertEqual(code, gate.ENFORCE_FAILED)
            self.assertIn("carry evidence the decision did not see", err)
            self.assertNotIn("low-risk", err)

    def test_disposition_records_the_evidence_digest(self) -> None:
        f = rec.Finding(file="a.py", line=1, claim="c", observations=[
            rec.Observation(source="seclint", tier="heuristic", confidence=1.0, evidence="one")])
        r = rec.Record(findings=[f])
        rec.set_disposition(r, f.id, "accept", "ok", reopens_if=["x"])
        self.assertTrue(f.decision_is_current())
        f.observations.append(rec.Observation(source="seclint", tier="heuristic", confidence=1.0, evidence="two"))
        self.assertFalse(f.decision_is_current())


class TestGovernanceScope(unittest.TestCase):
    def test_algol_and_harness_files_are_governance(self) -> None:
        paths = [".algol/allowed_signers", ".algol/tools/payload.py", ".github/workflows/algol-gate.yml",
                 ".claude/hooks/guard.sh", ".claude/commands/x.md", "CLAUDE.md", "sub/CLAUDE.md", ".mcp.json",
                 ".algol/record.json", ".algol/events.jsonl", ".algol/runs/a.txt", "src/a.py"]
        rows = gate.governance_rows(paths, [], Path("/r"))
        self.assertEqual(sorted(r["file"] for r in rows), sorted(paths[:8]))

    def test_payload_under_algol_is_scanned_and_flagged(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = project(tmp)
            git(root, "checkout", "-qb", "pr")
            (root / ".algol" / "tools").mkdir()
            (root / ".algol" / "tools" / "payload.py").write_text(KEY_LINE)
            (root / ".algol" / "allowed_signers").write_text("x@y ssh-ed25519 AAAA\n")
            git(root, "add", "-A")
            git(root, "commit", "-qm", "payload")
            code, err = quiet(gate.main, gate_args(root, "--base", "main", "--head", "pr",
                                                   "--policy-ref", "main", "--enforce"))
            self.assertEqual(code, gate.ENFORCE_FAILED)
            self.assertNotIn("low-risk", err)
            r = rec.Record.from_json((root / ".algol" / "record.json").read_text())
            claims = {(f.file, f.claim) for f in r.findings}
            self.assertIn((".algol/tools/payload.py", "seclint/aws-access-key"), claims)
            self.assertIn((".algol/allowed_signers", "algol/governance-change"), claims)


@unittest.skipUnless(shutil.which("ssh-keygen"), "ssh-keygen is needed to make a signing key")
class TestSignedProposals(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        tmp = self.tmp.name
        self.root = project(tmp)
        self.key = Path(tmp) / "key"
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

    def run_ci(self) -> tuple[int, str]:
        return quiet(gate.main, gate_args(self.root, "--base", "main", "--head", "pr", "--policy-ref", "main",
                                          "--require-signed-decisions", "--enforce"))

    def test_signed_decision_in_the_change_counts(self) -> None:
        root = self.root
        git(root, "checkout", "-qb", "pr")
        (root / "evil.py").write_text(KEY_LINE)
        git(root, "add", "-A")  # untracked files are batch 2
        quiet(gate.main, gate_args(root, "--base", "main"))
        decide_all(root)
        git(root, "add", "-A")
        self.signed_commit("signed decision")
        code, err = self.run_ci()
        self.assertEqual(code, 0, err)
        self.assertIn("counted 1 decision(s) proposed in this change", err)

    def test_signed_decision_cannot_be_moved_to_another_finding(self) -> None:
        root = self.root
        git(root, "checkout", "-qb", "pr")
        (root / "a.py").write_text(KEY_LINE)
        git(root, "add", "-A")  # untracked files are batch 2
        quiet(gate.main, gate_args(root, "--base", "main"))
        decide_all(root)
        git(root, "add", "-A")
        self.signed_commit("signed decision for a.py")
        # Transplant: a new secret in evil.py takes a.py's id and its accept.
        (root / "evil.py").write_text(KEY_LINE)
        r = rec.Record.from_json((root / ".algol" / "record.json").read_text())
        old = r.findings[0]
        r.findings.append(rec.Finding(file="evil.py", line=1, claim=old.claim, observations=list(old.observations),
                                      disposition=old.disposition, stable_id=old.id))
        (root / ".algol" / "record.json").write_text(r.to_json())
        git(root, "add", "-A")
        git(root, "commit", "-qm", "unsigned transplant")
        code, err = self.run_ci()
        self.assertEqual(code, gate.ENFORCE_FAILED, err)
        self.assertIn("did not count", err)


if __name__ == "__main__":
    unittest.main()
