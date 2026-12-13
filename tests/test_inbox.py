import unittest
from unittest.mock import patch

from scripts import inbox


class Inbox(unittest.TestCase):
    def test_stories(self):
        for name, prompt, expected in inbox.cases():
            with self.subTest(name=name):
                rows = inbox.preview(prompt)
                self.assertEqual(len(expected.split()), len(inbox.parts(prompt)))
                self.assertEqual(inbox.score(rows, expected.split()), (True, False))
                self.assertEqual(" ".join(r["text"] for r in rows), prompt)

    def test_projects_and_scope(self):
        a,b = inbox.preview("Check Auto now and review the wallet PR. Do not merge.")
        self.assertEqual((a["project"], a["priority"]), ("Router", "now"))
        self.assertEqual((b["project"], b["priority"]), ("Wallet", "plan"))
        self.assertIn("Do not merge.", b["text"])
        self.assertEqual([x["priority"] for x in inbox.preview(
            "Check Auto now. Review the PR. Fix the minor typo immediately. Draft a low priority note.")],
            ["now","plan","quick","later"])

    def test_change_is_a_proposal_and_new_input_is_independent(self):
        with patch("emin.runtime.setup", side_effect=AssertionError), patch("emin.pay.post", side_effect=AssertionError):
            rows = inbox.preview("Check Auto now. Stopp nur die Wallet-Prüfung.")
            self.assertEqual([(r["project"], r["kind"]) for r in rows], [("Router","task"),("Wallet","change")])
            self.assertEqual(inbox.preview("Do that.")[0]["kind"], "hold")

    def test_dont_inherit_permission_from_another_clause(self):
        for message in ["Don't check Auto and review the wallet.", "If ready, check Auto and review the PR.",
                        "Do not book.", "Maybe check the router and fix it.", "Don’t pause job 1."]:
            self.assertFalse(any(r["kind"] == "task" for r in inbox.preview(message)))
        for message in ["", "   ", "a"*6001]:
            with self.assertRaises(ValueError):
                inbox.preview(message)

    def test_model_cannot_rewrite_text_and_bad_responses_fail(self):
        def reply(messages, tools, **kwargs):
            self.assertEqual(tools, [])
            self.assertEqual(len(messages), 2)
            self.assertEqual(kwargs["response_format"]["type"], "json_schema")
            return {"choices":[{"message":answer, "finish_reason":"stop"}]}
        answer = {"content":'["task","detail"]'}
        pieces = ["Check the wallet.", "No edits."]
        rows,_ = inbox.classify(pieces, reply)
        self.assertEqual(rows[0]["text"], " ".join(pieces))
        for answer in [{"content":"[]"}, {"content":"{}"}, {"content":'["task","buy"]'},
                       {"content":'["task","hold"]',"tool_calls":[{"name":"buy"}]}]:
            with self.assertRaises(ValueError):
                inbox.classify(pieces, reply)

    def test_score_uses_source_position_after_grouping(self):
        rows = inbox.group(["One", "Two", "Three"], ["task","detail","task"])
        self.assertEqual(inbox.score(rows, ["task","task","hold"]), (False, True))
        self.assertEqual(inbox.score(rows, ["task","task","task"]), (False, False))
