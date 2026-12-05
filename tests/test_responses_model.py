"""Tests for responses_model: the /responses model command.

The contract it has to keep is ollama_model's: the prompt on stdin, the answer alone on
stdout, and a named failure with a non-zero exit when anything is wrong. The failure half
is what the tests are mostly for, because a model command that exits 0 with an empty answer
reads downstream as a clean review, which is the worst available outcome.

A real reasoning server puts a reasoning item in `output` before the message, so reading the
end of that list is wrong and a test holds the right behaviour.

Run: python -m unittest discover -s tests
"""
from __future__ import annotations

import io
import json
import sys
import unittest
import urllib.error
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "skills" / "algol" / "tools"))

import responses_model as rm  # noqa: E402
from quiet import silence as setUpModule, restore as tearDownModule  # noqa: E402,F401

URL = "http://example.invalid:8000/v1"


def message(text="the answer", with_reasoning=True):
    out = []
    if with_reasoning:
        # what a reasoning server sends first, and what reading output[-1] would miss
        out.append({"type": "reasoning", "summary": [], "content": []})
    out.append({"type": "message", "role": "assistant",
                "content": [{"type": "output_text", "text": text}]})
    return {"output": out}


def opener_for(payload, status=200):
    """A stand-in for urllib.request.urlopen that records the request it was given."""
    seen = {}

    class Resp(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def opener(req, timeout=None):
        seen["url"] = req.full_url
        seen["body"] = json.loads(req.data.decode("utf-8"))
        seen["headers"] = dict(req.header_items())
        seen["timeout"] = timeout
        if isinstance(payload, Exception):
            raise payload
        body = payload if isinstance(payload, (str, bytes)) else json.dumps(payload)
        if isinstance(body, str):
            body = body.encode("utf-8")
        return Resp(body)

    return opener, seen


class TestExtract(unittest.TestCase):
    def test_prefers_the_message_item_over_the_last_item(self) -> None:
        payload = {"output": [
            {"type": "message", "content": [{"text": "the answer"}]},
            {"type": "reasoning", "content": [{"text": "thinking out loud"}]},
        ]}
        self.assertEqual(rm.extract_text(payload), "the answer")

    def test_reads_past_a_leading_reasoning_item(self) -> None:
        self.assertEqual(rm.extract_text(message("hello")), "hello")

    def test_falls_back_to_the_last_text_bearing_item(self) -> None:
        payload = {"output": [{"type": "odd", "content": [{"text": "first"}]},
                              {"type": "odd", "content": [{"text": "second"}]}]}
        self.assertEqual(rm.extract_text(payload), "second")

    def test_takes_output_text_when_the_server_sends_it(self) -> None:
        self.assertEqual(rm.extract_text({"output_text": "short cut", "output": []}), "short cut")

    def test_joins_several_content_parts(self) -> None:
        payload = {"output": [{"type": "message",
                               "content": [{"text": "one"}, {"text": "two"}]}]}
        self.assertEqual(rm.extract_text(payload), "one\ntwo")

    def test_an_empty_answer_raises_rather_than_returning_nothing(self) -> None:
        for bad in ({}, {"output": []}, {"output": [{"type": "message", "content": []}]},
                    {"output": [{"type": "message", "content": [{"text": "   "}]}]},
                    {"output_text": "  ", "output": []}, [], "text"):
            with self.assertRaises(rm.ResponsesError):
                rm.extract_text(bad)


class TestAsk(unittest.TestCase):
    def test_sends_the_prompt_as_input_with_effort(self) -> None:
        opener, seen = opener_for(message())
        text = rm.ask(URL, "review this", "high", None, 30, opener=opener)
        self.assertEqual(text, "the answer")
        self.assertEqual(seen["url"], "http://example.invalid:8000/v1/responses")
        self.assertEqual(seen["body"], {"input": "review this", "reasoning": {"effort": "high"}})
        self.assertEqual(seen["headers"].get("Content-type"), "application/json")
        self.assertEqual(seen["timeout"], 30)

    def test_omits_effort_and_model_when_not_asked_for(self) -> None:
        opener, seen = opener_for(message())
        rm.ask(URL, "p", None, None, 30, opener=opener)
        self.assertEqual(seen["body"], {"input": "p"})

    def test_includes_the_model_when_given(self) -> None:
        opener, seen = opener_for(message())
        rm.ask(URL, "p", None, "some-model", 30, opener=opener)
        self.assertEqual(seen["body"]["model"], "some-model")

    def test_a_trailing_slash_does_not_double_up(self) -> None:
        opener, seen = opener_for(message())
        rm.ask(URL + "/", "p", None, None, 30, opener=opener)
        self.assertEqual(seen["url"], "http://example.invalid:8000/v1/responses")

    def test_an_http_error_is_named_with_its_body(self) -> None:
        err = urllib.error.HTTPError(URL, 503, "unavailable", {},
                                     io.BytesIO(b"model still loading"))
        opener, _ = opener_for(err)
        with self.assertRaises(rm.ResponsesError) as ctx:
            rm.ask(URL, "p", None, None, 30, opener=opener)
        self.assertIn("503", str(ctx.exception))
        self.assertIn("model still loading", str(ctx.exception))

    def test_an_unreachable_host_is_named(self) -> None:
        opener, _ = opener_for(urllib.error.URLError("nodename nor servname provided"))
        with self.assertRaises(rm.ResponsesError) as ctx:
            rm.ask(URL, "p", None, None, 30, opener=opener)
        self.assertIn("cannot reach", str(ctx.exception))

    def test_a_non_json_reply_is_named_and_quoted(self) -> None:
        opener, _ = opener_for("<html>proxy error</html>")
        with self.assertRaises(rm.ResponsesError) as ctx:
            rm.ask(URL, "p", None, None, 30, opener=opener)
        self.assertIn("not JSON", str(ctx.exception))
        self.assertIn("proxy error", str(ctx.exception))


class TestEffortIsPassedThrough(unittest.TestCase):
    """The accepted efforts are the server's, so the adapter must not hold a list of its
    own. One server took xhigh, medium and low and refused high, which a compiled-in
    ("low", "medium", "high") would have had exactly backwards."""

    def test_an_unlisted_effort_reaches_the_server(self) -> None:
        opener, seen = opener_for(message())
        rm.ask(URL, "p", "xhigh", None, 30, opener=opener)
        self.assertEqual(seen["body"]["reasoning"], {"effort": "xhigh"})

    def test_the_cli_does_not_refuse_an_unlisted_effort(self) -> None:
        old = sys.stdin
        try:
            sys.stdin = io.StringIO("p")
            # exits 1 because example.invalid cannot resolve, not 2 for a bad argument
            self.assertEqual(rm.main(["--base-url", URL, "--effort", "xhigh",
                                      "--timeout", "5"]), 1)
        finally:
            sys.stdin = old


class TestCli(unittest.TestCase):
    def test_no_base_url_exits_two(self) -> None:
        old = sys.stdin
        try:
            sys.stdin = io.StringIO("prompt")
            self.assertEqual(rm.main(["--base-url", "   "]), 2)
        finally:
            sys.stdin = old

    def test_an_unreachable_endpoint_exits_one_rather_than_zero(self) -> None:
        old = sys.stdin
        try:
            sys.stdin = io.StringIO("prompt")
            # example.invalid cannot resolve, by RFC 2606, so this exercises the real path
            self.assertEqual(rm.main(["--base-url", URL, "--timeout", "5"]), 1)
        finally:
            sys.stdin = old


if __name__ == "__main__":
    unittest.main()
