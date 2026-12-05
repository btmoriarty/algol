#!/usr/bin/env python3
"""Read a prompt on stdin, send it to an OpenAI-style /responses endpoint, print only the answer.

Usage: python3 responses_model.py --base-url URL [--effort low|medium|high] [--model NAME]
                                  [--timeout SECONDS]

A model command for qualify.py, ablation.py and --run-policy-review, the same contract as
ollama_model.py: the prompt arrives on stdin, the answer alone goes to stdout, and a failure
is named on stderr with a non-zero exit so the gate stops before it writes.

The endpoint is a self-hosted server speaking the /v1/responses API. Standard library only,
by Algol's floor, so neither the OpenAI SDK nor an httpx variant is needed: the request is
plain JSON over HTTP either way.

There is deliberately no default base URL. The servers this speaks to are somebody's private
infrastructure, and a hostname baked into a public repository is an invitation to scan it.
Pass --base-url, or set ALGOL_RESPONSES_URL, and keep the host out of anything committed.

The answer is read out of the `output` list rather than off its end. A reasoning model puts a
reasoning item in that list before the message, and which item is last is not a contract, so
the message item is preferred and the last text-bearing item is the fallback.

--effort is passed straight through, with no list of accepted values here, because the set is
the server's and differs between them. One server measured on 2026-12-04 took xhigh, medium and
low and refused high, naming the three in its 400, which is more use than a guess compiled into
this file. Omitting --effort is not the same as asking for no reasoning: the server applies its
own default, and on that one the default was xhigh.
"""
from __future__ import annotations
import argparse
import json
import os
import sys
import urllib.error
import urllib.request

MAX_SHOWN = 400  # of a reply that did not parse, named on stderr so the failure is diagnosable


class ResponsesError(Exception):
    """A named failure, so the caller fails closed rather than on an empty answer."""


def extract_text(payload: object) -> str:
    """The assistant's text from a /responses reply. Raises when there is none, rather
    than returning an empty string that would read downstream as an empty finding set."""
    if not isinstance(payload, dict):
        raise ResponsesError("reply is not a JSON object")
    # Some servers include the SDK's convenience field; take it when it is there.
    direct = payload.get("output_text")
    if isinstance(direct, str) and direct.strip():
        return direct
    output = payload.get("output")
    if not isinstance(output, list) or not output:
        raise ResponsesError("reply has no non-empty 'output' list")

    def texts(item: object) -> list[str]:
        if not isinstance(item, dict):
            return []
        content = item.get("content")
        if not isinstance(content, list):
            return []
        return [c["text"] for c in content
                if isinstance(c, dict) and isinstance(c.get("text"), str) and c["text"].strip()]

    for item in output:
        if isinstance(item, dict) and item.get("type") == "message":
            found = texts(item)
            if found:
                return "\n".join(found)
    for item in reversed(output):
        found = texts(item)
        if found:
            return "\n".join(found)
    raise ResponsesError("no item in 'output' carried text")


def ask(base_url: str, prompt: str, effort: str | None, model: str | None, timeout: int,
        opener=None) -> str:
    body: dict = {"input": prompt}
    if effort:
        body["reasoning"] = {"effort": effort}
    if model:
        body["model"] = model
    url = base_url.rstrip("/") + "/responses"
    req = urllib.request.Request(url, data=json.dumps(body).encode("utf-8"),
                                 headers={"Content-Type": "application/json"})
    open_url = opener or urllib.request.urlopen
    try:
        with open_url(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:MAX_SHOWN]
        raise ResponsesError(f"HTTP {exc.code} from {url}: {detail}") from exc
    except urllib.error.URLError as exc:
        raise ResponsesError(f"cannot reach {url}: {exc.reason}") from exc
    except OSError as exc:
        raise ResponsesError(f"cannot reach {url}: {exc}") from exc
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ResponsesError(f"reply from {url} is not JSON: {exc}; it began {raw[:MAX_SHOWN]!r}") from exc
    return extract_text(payload)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--base-url", default=os.environ.get("ALGOL_RESPONSES_URL", ""),
                    help="the endpoint's /v1 base URL, or set ALGOL_RESPONSES_URL")
    ap.add_argument("--effort", default=None,
                    help="passed through as reasoning.effort; the accepted values are "
                         "the server's, not a fixed list, and its 400 names them")
    ap.add_argument("--model", default=None, help="only needed when the server hosts several")
    ap.add_argument("--timeout", type=int, default=900)
    args = ap.parse_args(argv)

    if not args.base_url.strip():
        print("responses_model: give --base-url or set ALGOL_RESPONSES_URL; there is no default",
              file=sys.stderr)
        return 2
    try:
        text = ask(args.base_url.strip(), sys.stdin.read(), args.effort, args.model, args.timeout)
    except ResponsesError as exc:
        print(f"responses_model: {exc}", file=sys.stderr)
        return 1
    sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
