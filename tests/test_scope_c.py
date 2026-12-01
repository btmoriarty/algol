"""Tests for scope C (2026-12-01): Claude Code permission rules, the trusted
policy ref, the pinned snapshot with its manifest and merge check, model-command
hygiene, and signed decisions.

Run: python -m unittest discover -s tests
"""
from __future__ import annotations

import contextlib
import io
import json
import os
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
import init as init_mod  # noqa: E402
import merge_check  # noqa: E402
import permissions  # noqa: E402
import record as rec  # noqa: E402
import signatures  # noqa: E402
from quiet import silence as setUpModule, restore as tearDownModule  # noqa: E402,F401
from test_ai_security import git, repo  # noqa: E402


def event(f, state="accept"):
    """The event decide.py writes for a finding's disposition."""
    return {"finding": f.id, "file": f.file, "line": f.line, "claim": f.claim, "state": state,
            "evidence_sha256": f.disposition.evidence_sha256}


def quiet_call(fn, *args):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = fn(*args)
    return code, out.getvalue(), err.getvalue()


def algol_repo(tmp: str, files: dict[str, str]) -> Path:
    root = repo(tmp, files)
    quiet_call(init_mod.main, ["--root", tmp, "--project", "demo", "--compile"])
    git(root, "add", "-A")
    git(root, "commit", "-qm", "algol")
    return root


class TestPermissions(unittest.TestCase):
    ROUTING = {"undo_cost": [{"class": "irreversible", "paths": ["db/**", "**/migrations/**"]}]}

    def test_rules_are_anchored_and_governance_is_denied(self) -> None:
        settings, _ = permissions.build(self.ROUTING, Path("/r"))
        self.assertIn("Edit(/db/**)", settings["permissions"]["ask"])
        self.assertIn("Edit(/**/migrations/**)", settings["permissions"]["ask"])
        self.assertIn("Edit(/.algol/policy.toml)", settings["permissions"]["deny"])
        self.assertNotIn("sandbox", settings)

    def test_deny_mode(self) -> None:
        settings, _ = permissions.build(self.ROUTING, Path("/r"), mode="deny")
        self.assertIn("Edit(/db/**)", settings["permissions"]["deny"])
        self.assertNotIn("ask", settings["permissions"])

    def test_sandbox_paths_include_existing_wildcard_matches(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "app" / "migrations").mkdir(parents=True)
            settings, unexpressed = permissions.build(self.ROUTING, root, sandbox=True)
            deny = settings["sandbox"]["filesystem"]["denyWrite"]
            self.assertIn(str((root / "db").resolve()), deny)
            self.assertIn(str((root / "app" / "migrations").resolve()), deny)
            self.assertEqual(unexpressed, ["**/migrations/**"])

    def test_merge_keeps_existing_settings(self) -> None:
        existing = {"model": "x", "permissions": {"deny": ["Bash(rm -rf *)"], "allow": ["Read"]}}
        new, _ = permissions.build(self.ROUTING, Path("/r"))
        merged = permissions.merge_into(existing, new)
        self.assertEqual(merged["model"], "x")
        self.assertIn("Bash(rm -rf *)", merged["permissions"]["deny"])
        self.assertIn("Edit(/.algol/policy.toml)", merged["permissions"]["deny"])
        self.assertEqual(merged["permissions"]["allow"], ["Read"])


class TestPolicyRef(unittest.TestCase):
    def test_branch_cannot_weaken_its_own_review(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = algol_repo(tmp, {"a.py": "x = 1\n"})
            policy = root / ".algol" / "policy.toml"
            weakened = policy.read_text().replace('paths = ["**"]', 'paths = ["nothing/**"]')
            self.assertNotEqual(weakened, policy.read_text())
            policy.write_text(weakened)
            comp = root / ".algol" / "compiled"
            import compile_policy
            compile_policy.compile_policy(policy, comp)
            (root / "a.py").write_text("x = 2\n")
            args = ["--compiled", str(comp), "--root", str(root), "--base", "main", "--enforce"]
            # From the working tree, the weakened policy no longer sends a.py to policy-review.
            _, _, err = quiet_call(gate.main, args)
            self.assertNotIn("policy-review was recommended", err)
            # From the trusted ref, it still does.
            code, _, err = quiet_call(gate.main, args + ["--policy-ref", "main"])
            self.assertEqual(code, gate.ENFORCE_FAILED)
            self.assertIn("routing from the policy at main", err)
            self.assertIn("policy-review was recommended", err)


class TestSnapshotAndMerge(unittest.TestCase):
    def test_staged_snapshot_is_pinned_to_a_commit(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = repo(tmp, {"a.py": "x = 1\n"})
            (root / "a.py").write_text("x = 2\n")
            git(root, "add", "a.py")
            base, head, label = changed.pin_snapshot(root, None, None, True)
            self.assertIn("staged index", label)
            (root / "a.py").write_text("x = 3\n")
            git(root, "add", "a.py")  # re-staging after the pin changes nothing pinned
            self.assertEqual(changed.snapshot_reader(root, head)("a.py"), "x = 2\n")

    def test_manifest_and_merge_check(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = algol_repo(tmp, {"a.py": "x = 1\n"})
            git(root, "checkout", "-qb", "feature")
            (root / "a.py").write_text("x = 2\n")
            git(root, "commit", "-qam", "change")
            comp = root / ".algol" / "compiled"
            code, _, err = quiet_call(gate.main, ["--compiled", str(comp), "--root", str(root), "--base", "main",
                                                  "--head", "feature", "--enforce", "--waive", "policy-review"])
            self.assertEqual(code, 0, err)
            mpath = merge_check.latest_manifest(root)
            manifest = json.loads(mpath.read_text())
            self.assertEqual(manifest["head"], changed._git_out(root, "rev-parse", "feature"))
            self.assertEqual(manifest["files"]["a.py"], changed.blob_at(root, "feature", "a.py"))
            git(root, "checkout", "-q", "main")
            git(root, "merge", "-q", "--no-ff", "-m", "merge", "feature")
            self.assertEqual(merge_check.compare(root, manifest, "HEAD"), [])
            # A commit pushed after the review is caught.
            git(root, "checkout", "-q", "feature")
            (root / "a.py").write_text("x = eval(input())\n")
            (root / "b.py").write_text("y = 1\n")
            git(root, "add", "-A")
            git(root, "commit", "-qm", "after review")
            git(root, "checkout", "-q", "main")
            git(root, "reset", "-q", "--hard", "HEAD^1")
            git(root, "merge", "-q", "--no-ff", "-m", "merge2", "feature")
            diffs = merge_check.compare(root, manifest, "HEAD")
            self.assertTrue(any("a.py merged with content the gate did not review" in d for d in diffs))
            self.assertTrue(any("b.py changed in the merge but was not reviewed" in d for d in diffs))

    def test_unpinned_manifest_is_refused(self) -> None:
        self.assertTrue(merge_check.compare(Path("."), {"head": None}, "HEAD"))


class TestModelHygiene(unittest.TestCase):
    def test_command_gets_scrubbed_env_empty_cwd_and_masked_prompt(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            comp = root / ".algol" / "compiled"
            comp.mkdir(parents=True)
            (comp / "REVIEW.md").write_text("# Standards\n")
            (root / "a.py").write_text('key = "AKIAABCDEFGHIJKLMNOP"\n')
            probe = root / "probe.py"
            report = root / "probe.json"
            probe.write_text(
                "import json, os, sys\n"
                "prompt = sys.stdin.read()\n"
                f"json.dump({{'cwd': os.getcwd(), 'env': sorted(os.environ), 'leak': 'AKIAABCDEFGHIJKLMNOP' in prompt}}, open({str(report)!r}, 'w'))\n"
                "print(json.dumps({'finding_set': 1, 'findings': []}))\n")
            os.environ["ALGOL_TEST_SECRET"] = "x"
            try:
                gate.run_policy_review(root, comp, ["a.py"], f"{sys.executable} {probe}", 60, save=False,
                                       read=lambda rel: __import__("policy_review").mask_secrets(
                                           (root / rel).read_text()))
            finally:
                del os.environ["ALGOL_TEST_SECRET"]
            seen = json.loads(report.read_text())
            self.assertNotEqual(Path(seen["cwd"]).resolve(), root.resolve())
            self.assertNotIn("ALGOL_TEST_SECRET", seen["env"])
            self.assertFalse(seen["leak"])

    def test_model_env_passes_named_variables(self) -> None:
        os.environ["ALGOL_TEST_PASS"] = "1"
        try:
            self.assertIn("ALGOL_TEST_PASS", gate.model_env(["ALGOL_TEST_PASS"]))
            self.assertNotIn("ALGOL_TEST_PASS", gate.model_env())
        finally:
            del os.environ["ALGOL_TEST_PASS"]


@unittest.skipUnless(shutil.which("ssh-keygen"), "ssh-keygen is needed to make a signing key")
class TestSignedDecisions(unittest.TestCase):
    def test_only_signed_decisions_count(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = repo(tmp, {"a.py": "x = 1\n"})
            key = Path(tmp) / "key"
            subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", str(key)], check=True)
            pub = (Path(tmp) / "key.pub").read_text().strip()
            signers = f't@t namespaces="git" {pub}\n'
            f1 = rec.Finding(file="a.py", line=1, claim="c1", observations=[])
            f2 = rec.Finding(file="a.py", line=2, claim="c2", observations=[])
            r = rec.Record(findings=[f1, f2])
            rec.set_disposition(r, f1.id, "accept", "ok", reopens_if=["x"], by="t")
            rec.set_disposition(r, f2.id, "accept", "ok", reopens_if=["x"], by="t")
            events = root / ".algol" / "events.jsonl"
            events.parent.mkdir(exist_ok=True)
            events.write_text(json.dumps(event(f1)) + "\n")
            git(root, "add", "-A")
            subprocess.run(["git", "-C", str(root), "-c", "user.name=t", "-c", "user.email=t@t",
                            "-c", "gpg.format=ssh", "-c", f"user.signingkey={key}",
                            "commit", "-qS", "-m", "signed decision"], check=True, capture_output=True)
            with events.open("a") as fh:
                fh.write(json.dumps(event(f2)) + "\n")
            git(root, "commit", "-qam", "unsigned decision")
            unsigned = signatures.unsigned_decisions(r, root, signers, "HEAD")
            self.assertEqual(unsigned, [f2.id])

    def test_missing_signers_file_is_an_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(signatures.SignatureError):
                signatures.allowed_signers(Path(tmp), None)


if __name__ == "__main__":
    unittest.main()
