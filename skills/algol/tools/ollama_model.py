#!/usr/bin/env python3
"""Read a prompt on stdin, send it to a local ollama model, print only the answer.

Usage: python3 ollama_model.py MODEL [--think low|medium|high] [--ctx N]

A model command for qualify.py, ablation.py and --run-policy-review. `ollama run` does not
work as one: in a pipe it wraps long lines, which breaks JSON strings, and it mixes terminal
escapes into the answer. This calls ollama's HTTP API instead. The context window is set
explicitly (default 16384 tokens), because ollama's default is small enough to cut off a
review prompt without saying so. Standard library only.
"""
from __future__ import annotations
import json
import os
import sys
import urllib.request


def main(argv: list[str]) -> int:
    if not argv or argv[0].startswith("-"):
        print(__doc__, file=sys.stderr)
        return 2
    model, rest = argv[0], argv[1:]
    think = rest[rest.index("--think") + 1] if "--think" in rest else None
    ctx = int(rest[rest.index("--ctx") + 1]) if "--ctx" in rest else 16384
    body = {"model": model, "prompt": sys.stdin.read(), "stream": False,
            "options": {"num_ctx": ctx}}
    if think:
        body["think"] = think
    host = os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434")
    if not host.startswith("http"):
        host = "http://" + host
    req = urllib.request.Request(host.rstrip("/") + "/api/generate", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=900) as resp:
        out = json.load(resp)
    sys.stdout.write(out.get("response", ""))
    if out.get("done_reason") not in (None, "stop"):
        print(f"ollama_model: stopped early ({out.get('done_reason')})", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
