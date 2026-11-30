import io
import json
import unittest
import urllib.error

from thebrain import claude_api

KEY = "sk-ant-" + "q" * 30


class Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def answer(obj):
    return lambda req, timeout=None: Resp(json.dumps(obj).encode())


class AskJsonTests(unittest.TestCase):
    def test_request_shape(self):
        req = claude_api.build_json_request(KEY, "claude-opus-5-5", "Sys", "Frage", {"type": "object"})
        body = json.loads(req.data)
        self.assertEqual(body["output_config"], {"format": {"type": "json_schema", "schema": {"type": "object"}}})
        self.assertEqual(body["system"], "Sys")
        self.assertEqual(body["messages"], [{"role": "user", "content": "Frage"}])
        self.assertNotIn(KEY, req.data.decode())
        self.assertEqual(req.get_header("X-api-key"), KEY)

    def test_ok_and_errors(self):
        ok = {"stop_reason": "end_turn", "content": [{"type": "text", "text": '{"a": 1}'}]}
        self.assertEqual(claude_api.ask_json(KEY, "m", "s", "p", {}, urlopen=answer(ok)), {"a": 1})
        for bad in ({"stop_reason": "refusal", "content": []},
                    {"stop_reason": "max_tokens", "content": [{"type": "text", "text": '{"a"'}]},
                    {"stop_reason": "end_turn", "content": [{"type": "text", "text": "kein json"}]},
                    {"stop_reason": "end_turn", "content": [{"type": "text", "text": "[1]"}]}):
            with self.assertRaises(claude_api.ApiCallError):
                claude_api.ask_json(KEY, "m", "s", "p", {}, urlopen=answer(bad))

    def test_key_not_in_error(self):
        def failing(req, timeout=None):
            raise urllib.error.HTTPError(req.full_url, 400, "x", {}, io.BytesIO(
                json.dumps({"error": {"message": "falsch: " + KEY}}).encode()))
        with self.assertRaises(claude_api.ApiCallError) as cm:
            claude_api.ask_json(KEY, "m", "s", "p", {}, urlopen=failing)
        self.assertNotIn(KEY, str(cm.exception))


if __name__ == "__main__":
    unittest.main()
