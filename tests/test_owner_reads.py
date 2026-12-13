"""Owner lookups through the disposable WhatsApp bridge and local OptMem."""
import json
import unittest
from itertools import count
from unittest.mock import patch

from emin import voice
from scripts.assistant import Board

if __package__:
    from . import test_assistant
else:
    import test_assistant


class OwnerReads(unittest.TestCase):
    # Reuse the bridge fixture without inheriting its entire test suite.
    message = test_assistant.PiAssistant.message
    drain = test_assistant.PiAssistant.drain

    def setUp(self):
        test_assistant.PiAssistant.setUp(self)
        self.ids = count()
        self.model = self.enterContext(patch.object(self.a, "model", return_value={"content": "Paris."}))

    def ask(self, text, *, spoken=False):
        self.message(None if spoken else text, str(next(self.ids)))
        if spoken:
            row, = self.s.rows("SELECT * FROM wa_voice")
            with patch.object(voice, "download", return_value=b"audio"), \
                    patch.object(voice, "transcribe", return_value=text):
                voice.process(self.s, None, None, row)
        if job := self.s.claim("chat"):
            self.a.run(job)
        self.model.assert_not_called()
        reply = " ".join(self.drain()).casefold()
        self.assertTrue(reply, text)
        return reply

    def assert_private(self, *terms, question="What is the capital of France?"):
        self.message(question, "unrelated")
        self.a.run(self.s.claim("chat"))
        self.model.assert_called_once()
        messages = self.model.call_args.args[2]
        self.assertEqual(question, messages[-1]["content"])
        for term in terms:
            self.assertNotIn(term, str(messages).casefold())

    def test_note_after_reset_and_spoken_lookup(self):
        self.ask("Remember this my seat preference is window, row 18.")
        self.ask("Start a new chat")
        for reply in (self.ask("Recall: seat."), self.ask("Recall: seat.", spoken=True),
                      self.ask("What did I save about my seat preference?", spoken=True)):
            self.assertIn("window", reply)
            self.assertIn("18", reply)
        self.assert_private("window", "row 18")

    def test_refusal_does_not_read_note(self):
        self.ask("Remember this: My seat preference is window, row 18.")
        with patch("emin.agents.memory") as memory:
            self.assert_private("window", "row 18",
                                question="Don't read my notes. What did I save about my seat preference?")
            memory.assert_not_called()

    def test_inbox_after_reset_and_archive(self):
        board = Board(self.s, test_assistant.FakeModel())
        self.message("Review the lighthouse article.", "task")
        board.collect()
        self.s.finish(self.s.claim("chat"), "OK")
        self.drain()
        self.ask("Start a new chat")
        self.assertIn("lighthouse", self.ask("Show me my inbox"))
        self.assertIn("lighthouse", self.ask("What’s still on my list?", spoken=True))
        self.assertIn("lighthouse", self.ask("Could you show me my open tasks?", spoken=True))
        self.assertIn("lighthouse", self.ask("List my pending tasks."))
        task, = board.list()
        board.edit(dict(op="archive", id=task["id"], revision=task["revision"]))
        self.assertNotIn("lighthouse", self.ask("Show me my inbox"))
        self.assert_private("lighthouse")

    def test_only_enabled_reminders(self):
        self.ask("/remind 1h 1 water the basil")
        self.assertIn("basil", self.ask("What reminders do I have?"))
        path = self.s.home / "config.json"
        cfg = json.loads(path.read_text())
        cfg["features"] = {"reminders": False}
        path.write_text(json.dumps(cfg))
        self.assertNotIn("basil", self.ask("What reminders do I have?"))
        self.assert_private("basil")

    def test_german_lookup_and_missing_topic(self):
        self.ask("Merk dir: Mein Fahrrad heißt Mango.")
        self.ask("Neuer Chat")
        self.assertIn("mango", self.ask("Was habe ich über mein Fahrrad gespeichert?", spoken=True))
        self.assertIn("couldn’t find", self.ask("What did I save about my suitcase?"))
        with patch("emin.agents.memory") as memory:
            self.assertIn("which word", self.ask("What did I save about it?"))
            memory.assert_not_called()

    def test_task_status_and_duplicate_delivery(self):
        board = Board(self.s, test_assistant.FakeModel())
        self.message("Review the lighthouse article.", "task")
        board.collect()
        self.s.finish(self.s.claim("chat"), "OK")
        self.drain()
        for _ in range(2):
            self.message("What tasks do I have left?", "check")
        reply, = self.drain()
        self.assertIn("proposed", reply)
        board.edit(dict(board.list()[0], op="teach", project="Test", kind="task", priority="now"))
        reply = self.ask("Was muss ich noch erledigen?", spoken=True)
        self.assertIn("lighthouse", reply)
        self.assertNotIn("proposed", reply)
        self.assertFalse(self.s.rows("SELECT * FROM charges"))

    def test_missing_board_and_disabled_reads(self):
        self.assertIn("set up", self.ask("Can you show me my inbox?"))
        path = self.s.home / "config.json"
        cfg = json.loads(path.read_text())
        cfg["features"] = {"inbox": False, "memory": False}
        path.write_text(json.dumps(cfg))
        with patch("emin.agents.memory") as memory:
            self.assertIn("off", self.ask("Show me my inbox", spoken=True))
            self.assertIn("off", self.ask("What did I save about my bike?", spoken=True))
            memory.assert_not_called()
