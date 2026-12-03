import io
import json
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "skills" / "algol" / "tools"))
import ollama_model  # noqa: E402


class FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def fake_urlopen(answer, done_reason="stop"):
    sent = {}

    def urlopen(req, timeout=None):
        sent["url"] = req.full_url
        sent["body"] = json.loads(req.data)
        return FakeResponse(json.dumps({"response": answer, "done_reason": done_reason}).encode())
    return urlopen, sent


class OllamaModelTest(unittest.TestCase):
    def run_main(self, argv, prompt, answer, done_reason="stop"):
        urlopen, sent = fake_urlopen(answer, done_reason)
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(ollama_model.urllib.request, "urlopen", urlopen), \
             mock.patch.object(sys, "stdin", io.StringIO(prompt)), \
             mock.patch.object(sys, "stdout", out), mock.patch.object(sys, "stderr", err), \
             mock.patch.dict(ollama_model.os.environ, {}, clear=False):
            ollama_model.os.environ.pop("OLLAMA_HOST", None)
            code = ollama_model.main(argv)
        return code, out.getvalue(), err.getvalue(), sent

    def test_long_answer_comes_back_unwrapped(self):
        answer = json.dumps({"findings": [{"claim": "word " * 60}]})
        code, out, _, sent = self.run_main(["gpt-oss:20b"], "review this", answer)
        self.assertEqual(code, 0)
        self.assertEqual(out, answer)
        self.assertNotIn("\n", out)
        self.assertEqual(sent["url"], "http://127.0.0.1:11434/api/generate")
        self.assertEqual(sent["body"]["prompt"], "review this")
        self.assertFalse(sent["body"]["stream"])
        self.assertEqual(sent["body"]["options"]["num_ctx"], 16384)
        self.assertNotIn("think", sent["body"])

    def test_think_and_context_are_passed(self):
        _, _, _, sent = self.run_main(["m", "--think", "low", "--ctx", "8192"], "p", "{}")
        self.assertEqual(sent["body"]["think"], "low")
        self.assertEqual(sent["body"]["options"]["num_ctx"], 8192)

    def test_truncated_answer_fails(self):
        code, _, err, _ = self.run_main(["m"], "p", '{"findings": [', done_reason="length")
        self.assertEqual(code, 1)
        self.assertIn("stopped early", err)

    def test_missing_model_is_a_usage_error(self):
        code, _, err, _ = self.run_main([], "p", "{}")
        self.assertEqual(code, 2)


if __name__ == "__main__":
    unittest.main()
