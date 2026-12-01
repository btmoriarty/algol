"""Regression tests for signature hardening (threat coverage row 25): a
repository cannot fake a good signature through gpg.program, and a script named
ssh-keygen first on PATH cannot stand in for the real one.

Run: python -m unittest discover -s tests
"""
from __future__ import annotations

import os
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "skills" / "algol" / "tools"))

import signatures  # noqa: E402
from quiet import silence as setUpModule, restore as tearDownModule  # noqa: E402,F401
from test_ai_security import git, repo  # noqa: E402


def forged_commit(root: Path, header: str) -> str:
    """Write a commit object carrying a made-up signature block and return its id."""
    tree = subprocess.run(["git", "-C", str(root), "write-tree"], capture_output=True, text=True).stdout.strip()
    parent = subprocess.run(["git", "-C", str(root), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    body = (f"tree {tree}\nparent {parent}\nauthor t <t@t> 1764600000 +0000\n"
            f"committer t <t@t> 1764600000 +0000\n"
            f"gpgsig -----BEGIN {header} SIGNATURE-----\n AAAA\n -----END {header} SIGNATURE-----\n\nforged\n")
    proc = subprocess.run(["git", "-C", str(root), "hash-object", "-t", "commit", "-w", "--stdin"],
                          input=body, capture_output=True, text=True)
    return proc.stdout.strip()


def script(path: Path, text: str) -> None:
    path.write_text(text)
    path.chmod(path.stat().st_mode | stat.S_IEXEC)


class TestSignatureHardening(unittest.TestCase):
    def test_repository_gpg_program_cannot_fake_a_good_signature(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = repo(tmp, {"a.py": "x = 1\n"})
            fake = Path(tmp) / "fake-gpg.sh"
            script(fake, "#!/bin/sh\necho '[GNUPG:] GOODSIG 0000 t <t@t>' >&2\necho '[GNUPG:] VALIDSIG 0000' >&2\n"
                         "exit 0\n")
            git(root, "config", "gpg.program", str(fake))
            sha = forged_commit(root, "PGP")
            self.assertEqual(signatures.verified_commits(root, {sha}, 't@t ssh-ed25519 AAAA\n'), set())

    @unittest.skipUnless(os.path.isfile("/usr/bin/ssh-keygen") or os.path.isfile("/bin/ssh-keygen"),
                         "needs ssh-keygen at a fixed system path")
    def test_ssh_keygen_on_path_cannot_stand_in(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = repo(tmp, {"a.py": "x = 1\n"})
            bindir = Path(tmp) / "bin"
            bindir.mkdir()
            script(bindir / "ssh-keygen", "#!/bin/sh\necho 'Good \"git\" signature for t@t'\nexit 0\n")
            sha = forged_commit(root, "SSH")
            old = os.environ["PATH"]
            os.environ["PATH"] = f"{bindir}{os.pathsep}{old}"
            try:
                self.assertEqual(shutil.which("ssh-keygen"), str(bindir / "ssh-keygen"))
                self.assertEqual(signatures.verified_commits(root, {sha}, 't@t ssh-ed25519 AAAA\n'), set())
            finally:
                os.environ["PATH"] = old


if __name__ == "__main__":
    unittest.main()
