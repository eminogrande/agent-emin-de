import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.assistant_check import CASES, Lookup, directory, scenarios, score


class TestRehearsal(unittest.TestCase):
    def test_sets(self):
        for name in ("assistant-cases", "lookup-controls", "lookup-challenge", "capability-pairs", "tool-conversation", "setup-cases"):
            path = CASES.with_name(name + ".json")
            self.assertTrue(scenarios(path))
        for turns in directory().values():
            self.assertEqual([t["via"] for t in turns], ["bridge", "bridge"])

    def test_reject_broken_prompts(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "case.json"
            for turn in ({"text":"hello", "expext":"hi"}, {"text":"x", "voice":"y"}, {"text":"x", "silent":"false"},
                         {"tick":-1}, {"voice":"hello", "expect":[]}, {"text":None}):
                path.write_text(json.dumps({"example":[turn]}))
                with self.assertRaises(ValueError):
                    scenarios(path)

    def test_checks(self):
        case = dict(expect=["window", "18"], avoid="aisle", via="model+notes",
                    tasks=0, bubbles=1, label="question", any=["seat", "row"])
        self.assertFalse(score(case, ["Window, row 18"], "model+notes", ["question"]))
        self.assertEqual(len(score(case, ["aisle 18"], "bridge", ["task"])), 6)
        self.assertTrue(score({"silent":True}, ["duplicate"], "bridge", []))
        self.assertFalse(score({"silent":True}, [], "bridge", []))
        self.assertTrue(score({"expect":"text"}, ["context"], "bridge", []))
        self.assertTrue(score({"any":["text","type"]}, ["context"], "bridge", []))

    def test_voice_preview_never_satisfies_or_fails_an_answer_check(self):
        case = {"answer_only":True,"expect":"can’t install","avoid":"i can install"}
        out = ["you mean whether i can install it?", "i can’t install it"]
        self.assertFalse(score(case, out, "bridge", [], preview=True))
        self.assertTrue(score(case, list(reversed(out)), "bridge", [], preview=True))
        self.assertTrue(score(case, out, "bridge", []))

    def test_low_margin_never_reads_and_close_note_matches(self):
        class Vector(float):
            def __matmul__(self, other):
                return self * other

        lookup = Lookup(lambda text: Vector(1))
        lookup.bank = {"notes":[Vector(.90)], "chat":[Vector(.89)]}
        with patch("scripts.assistant_check.agents.memory", return_value="#1 date window") as read:
            self.assertIsNone(lookup.find(None, {"goal":"seat"}))
            read.assert_not_called()
            lookup.bank["chat"] = [Vector(.8)]
            self.assertEqual(lookup.find(None, {"goal":"seat"}), ("notes", "window"))
