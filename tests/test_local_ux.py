"""An agent can correct an invalid local request without seeing owner data."""
import json
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

from emin import links, offline, runtime, whatsapp
from scripts.assistant import Board


class LocalRecovery(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.s = runtime.setup(tmp.name)
        whatsapp.init(self.s)
        Board(self.s, Mock())
        self.cli = [sys.executable, "-m", "emin.offline", "--home", tmp.name]
        with self.s.db(True) as db:
            db.execute("UPDATE wa SET owner='owner:private'")

    def mcp(self, calls):
        frames = [("initialize", {})] + [
            ("tools/call", {"name": name, "arguments": args}) for name, args in calls]
        raw = "".join(json.dumps(dict(jsonrpc="2.0", id=i, method=m, params=p)) + "\n"
                      for i, (m, p) in enumerate(frames))
        output = subprocess.check_output(self.cli + ["mcp"], input=raw, text=True)
        self.assertNotIn("private", output)
        return [json.loads(line) for line in output.splitlines()[1:]]

    def test_mcp_repairs_invalid_calls_in_one_session(self):
        wrong = [
            ("memory.note", {"text": "private\nline"}, "one line"),
            ("memory.recall", {"text": "private"}, "term"),
            ("inbox.list", {"status": "private"}, "reviewed, proposed or all"),
            ("reminders.list", {"owner": "private"}, "{}"),
            ("reminders.create", {"text": "private", "every": "soon"}, "15m"),
            ("reminders.create", {"text": "private", "every": "1d", "count": True}, "count"),
            ("reminders.create", {"text": "private\0", "every": "1d"}, "text"),
            ("reminders.cancel", {"id": "private"}, "reminders.list"),
            ("discovery.lookup", {"service": "private"*80}, "500"),
            ("private", {}, "local list"),
        ]
        replies = self.mcp([(n, a) for n, a, _ in wrong] + [
            ("reminders.list", {}), ("reminders.create", {"text": "water herbs", "every": "1d"})])
        for (_, _, hint), reply in zip(wrong, replies):
            self.assertEqual(reply["error"]["code"], -32602)
            self.assertIn(hint, reply["error"]["message"])
        self.assertEqual(replies[-2]["result"]["content"][0]["text"], "[]")
        reminder = json.loads(replies[-1]["result"]["content"][0]["text"])
        self.assertEqual(offline.call(self.s, "reminders.cancel", reminder), {"cancelled": True})
        self.assertFalse(self.s.rows("SELECT * FROM outgoing"))
        self.assertFalse((self.s.home / "memory").exists())

    def test_cli_does_not_echo_rejected_input_or_offer_disabled_tools(self):
        for name, value, hint in [
                ("memory.note", "private", "JSON object"),
                ("memory.note", '{"text":"private","file":"private"}', "only these fields: text"),
                ("discovery.lookup", '{"service":"private"}', "unavailable")]:
            proc = subprocess.run(self.cli + ["--only", "memory", "call", name, "-"],
                                  input=value, text=True, capture_output=True)
            self.assertEqual(proc.returncode, 2)
            self.assertIn(hint, proc.stderr)
            self.assertNotIn("private", proc.stderr)
        self.assertFalse((self.s.home / "memory").exists())

    def test_ambiguous_tool_choice_keeps_the_language_and_next_name_local(self):
        def ask(text, records=(), topic="tools", lang="en"):
            self.s.submit("inbox", text, "chat")
            job = self.s.claim("chat")
            body = links.reply(self.s, job, {"tools": {}}, list(records), topic, lang)
            self.s.finish(job, body or "")
            route = self.s.rows("SELECT text FROM events WHERE job=? AND kind='capability'", job["id"])
            return body, [{"job": job["id"], "kind": "done", "text": body}], route

        for text, topic, question, route, linked in [
                ("can you use IBAN or Wallet tools?", "tools", "which tool do you mean?", "name.en", "IBAN tool"),
                ("can you use IBAN or Wallet tools?", "chat", "which tool do you mean?", "name.en", "IBAN tool"),
                ("kannst du IBAN oder Wallet tools nutzen?", "wallet", "welches tool meinst du?", "name.de", "IBAN-Tool")]:
            body, records, events = ask(text, topic=topic)
            self.assertEqual(body, question)
            self.assertEqual([e["text"] for e in events], [route])
            answer, _, _ = ask("IBAN", records, topic="chat")
            self.assertIn(linked, answer)
        self.assertIsNone(ask("write a story about IBAN or Wallet tools", topic="chat")[0])
        self.assertIsNone(ask("can you use IBAN or Missing tools?", topic="chat")[0])
        body, records, events = ask("https://iban.paymentrequired.com https://passkey.paymentrequired.com")
        self.assertEqual(body, "which tool do you mean?")
        self.assertEqual([e["text"] for e in events], ["name.en"])
        self.assertIn("IBAN tool", ask("IBAN", records)[0])

    def test_optional_tools_reject_bad_input_before_model_work(self):
        with patch.object(offline, "available", return_value=True), \
                patch.object(offline, "classifier") as classify, \
                patch.object(offline.voice, "transcribe") as transcribe:
            with self.assertRaisesRegex(offline.ToolInput, "500"):
                offline.call(self.s, "decisions.classify", {"text": "a"*501})
            with self.assertRaisesRegex(offline.ToolInput, "base64"):
                offline.call(self.s, "voice.transcribe", {"audio": "private!"})
            classify.assert_not_called()
            transcribe.assert_not_called()
            transcribe.side_effect = offline.voice.LongNote("private")
            with self.assertRaisesRegex(offline.ToolInput, "one minute"):
                offline.call(self.s, "voice.transcribe", {"audio": "YWJj"})
