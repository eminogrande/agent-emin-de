"""Real bridge and HTTP server with disposable state and offline model substitutes."""
import http.client
import io
import json
import os
import secrets
import tempfile
import threading
import unittest
from contextlib import contextmanager, redirect_stderr
from pathlib import Path
from unittest.mock import patch

from scripts import inbox, probe


class ProbeTest(unittest.TestCase):
    def setUp(self):
        base = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.profile, self.home = base / "owner", base / "probe"
        self.profile.mkdir()
        cfg = dict(cea_model="local", local=dict(url="http://127.0.0.1:9933/v1/chat/completions",
                   model="test-local", key_env="secret"), tools={"private": {"token": "secret"}})
        (self.profile / "config.json").write_text(json.dumps(cfg))
        (self.profile / "WHATSAPP.md").write_text("Short test answers.")
        (self.profile / "state.db").write_bytes(b"private")
        (self.profile / "whatsapp.key").write_bytes(b"secret")
        self.token = secrets.token_hex(24)
        self.enterContext(patch.dict(os.environ, EMIN_ASSISTANT="1"))
        model = self.enterContext(patch.object(probe, "Intent")).return_value
        model.suggest.side_effect = inbox.preview
        self.decision = model.decisions.predict_with_language
        self.decision.return_value = ("chat", "en")
        self.sender = self.enterContext(patch.object(probe.whatsapp, "request", side_effect=AssertionError))
        self.post = self.enterContext(patch.object(probe.agents.pay, "post"))
        self.post.return_value = ({"choices": [{"message": {"content": "Please share it."},
                                                "finish_reason": "stop"}]}, {})

    @contextmanager
    def server(self):
        with probe.isolated(self.profile, self.home, self.home / "weights") as respond:
            handler = probe.handler(self.token.encode(), respond)
            with probe.HTTPServer(("127.0.0.1", 0), handler) as server:
                self.port = server.server_port
                thread = threading.Thread(target=server.serve_forever, args=(.01,))
                thread.start()
                try:
                    yield
                finally:
                    server.shutdown()
                    thread.join()

    def request(self, payload=None, *, path="/chat", auth=True, mime="application/json"):
        client = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        try:
            headers = {"Content-Type": mime}
            if auth:
                headers["Authorization"] = "Bearer " + self.token
            client.request("GET" if payload is None else "POST", path, payload, headers)
            response = client.getresponse()
            return response.status, json.load(response)
        finally:
            client.close()

    def chat(self, text):
        status, data = self.request(json.dumps({"text": text}))
        self.assertEqual(status, 200)
        return " ".join(data["replies"])

    def test_local_only_bridge_and_restart(self):
        with self.server():
            code, info = self.request(path="/ready", auth=False)
            self.assertEqual((code, info["status"]), (200, "ok"))
            self.assertTrue(info["revision"])
            self.assertIn("remember", self.chat("Remember this: My bike is called Plum."))
            self.assertIn("share", self.chat("Review the lighthouse article."))
            self.decision.assert_called_with("Review the lighthouse article.")
            self.assertIn("fresh chat", self.chat("Start a new chat"))
        with self.server():
            self.assertIn("Plum", self.chat("Recall: bike"))
            self.assertIn("lighthouse", self.chat("/inbox"))
        self.post.assert_called_once()
        spec, body = self.post.call_args.args[3:5]
        self.assertEqual(spec, dict(url="http://127.0.0.1:9933/v1/chat/completions",
                                    model="test-local", loopback=True))
        self.assertIn("Short test answers.", body["messages"][0]["content"])
        self.assertNotIn("tools", body)
        self.sender.assert_not_called()
        self.assertNotIn("secret", (self.home / "config.json").read_text())
        self.assertFalse((self.home / "whatsapp.key").exists())
        self.assertEqual((self.profile / "state.db").read_bytes(), b"private")

    def test_input_and_logs(self):
        logs = io.StringIO()
        with redirect_stderr(logs), self.server():
            self.assertEqual(self.request(b"private", auth=False)[0], 401)
            self.assertEqual(self.request(b"private", mime="text/plain")[0], 415)
            self.assertEqual(self.request(path="/private")[0], 404)
            for value in ("", "  ", [], 2, "a"*4097, "a\0b", "/work private text", " /wallet", "/local query"):
                self.assertEqual(self.request(json.dumps(dict(text=value)))[0], 400)
            for raw in (b"{", b"[]", b'{"text":"private","owner":"x"}', b"x"*33000):
                self.assertEqual(self.request(raw)[0], 400)
            self.assertFalse(probe.runtime.Store(self.home).rows("SELECT * FROM inbound"))
        self.assertNotIn("private", logs.getvalue())
        self.assertNotIn(self.token, logs.getvalue())
        self.post.assert_not_called()

    def test_refuses_shared_or_nonlocal_profile(self):
        self.home.mkdir()
        (self.home / "state.db").touch()
        for target in (self.profile, self.profile / "nested", self.home):
            with self.assertRaises(ValueError), probe.isolated(self.profile, target, self.home):
                self.fail("Unexpected shared home")
        for cfg in ({"cea_model": "auto"}, {"cea_model": "local", "local": {"url": "https://example.org"}}):
            (self.profile / "config.json").write_text(json.dumps(cfg))
            with self.assertRaises(ValueError), probe.isolated(self.profile, self.home / "fresh", self.home):
                self.fail("Unexpected profile")
