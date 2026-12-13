import json
import tempfile
import unittest
from unittest.mock import patch

from emin import agents, runtime, whatsapp
from scripts.scenarios import scenarios, trial


def response(message=None, tool=None, **args):
    msg = dict(content=message)
    if tool:
        msg["tool_calls"] = [dict(id="t", type="function",
                                  function=dict(name=tool, arguments=json.dumps(args)))]
    return dict(choices=[dict(message=msg, finish_reason="tool_calls" if tool else "stop")])


class Scenarios(unittest.TestCase):
    def test_new_while_reply_in_flight_survives_restart(self):
        with tempfile.TemporaryDirectory() as tmp:
            s = runtime.setup(tmp)
            whatsapp.init(s)
            runtime.command(s, "Old message")
            old = s.claim("chat")
            s.submit("travel", "Find hotels")
            m = dict(type="text", id="one", text={"body":"/new"}, **{"from":"user:a"})
            whatsapp.ingest(s, {"next_offset":1, "entry":[{"changes":[
                {"field":"messages","value":{"messages":[m]}}]}]})
            self.assertIn("Fresh chat", s.rows("SELECT text FROM outgoing")[0]["text"])
            s.finish(old, "Late reply")
            a = agents.Agents(runtime.setup(tmp))
            with a.pool, patch.object(a, "model", return_value={"content":"hi"}) as model:
                runtime.command(s, "New topic")
                a.run(s.claim("chat"))
                messages = model.call_args.args[2]
                self.assertEqual([m["content"] for m in messages[1:]], ["New topic"])
                self.assertIn("Find hotels", messages[0]["content"])
                self.assertTrue(s.rows("SELECT id FROM events WHERE text='Late reply'"))

    def test_real_memory_and_control_in_disposable_state(self):
        replies = iter([response("OK"), response("OK"), response("Saturday"), response("Unknown"),
                        response("Samstag"), response(tool="memory", action="save", text="Tea: rooibos"),
                        response(tool="memory", action="find", text="tea"), response("Rooibos"),
                        response("OK"), *[response(tool="control", action=k, number=1,
                                        change="Berlin" if k=="steer" else "")
                                        for k in ("steer","pause","resume","stop")],
                        response("Yes"), response(tool="dispatch", project="kaffee", brief="Kaffee"),
                        response(tool="dispatch", project="trip", brief="Write PAJE to trip.txt"),
                        response(tool="assign", worker="builder", task="Write PAJE to trip.txt"),
                        response(tool="write", name="trip.txt", content="PAJE"),
                        response("Created trip.txt"), response("Verified trip.txt")])

        def complete(messages, tools):
            if messages[-1]["role"] == "tool" and messages[-2]["tool_calls"][0]["function"]["name"] == "memory":
                self.assertIn("rooibos", messages[-1]["content"])
            return next(replies)

        with patch("emin.pay.post", side_effect=AssertionError):
            results = list(scenarios(complete))
        self.assertEqual(15, len(results))
        self.assertEqual([], [r for r in results if not r["passed"]])

    def test_no_local_tool_execution(self):
        def attempt(messages, tools):
            self.assertEqual([], tools)
            return response(tool="dispatch", project="inbox", brief="Unrequested")

        with trial(attempt) as a:
            self.assertIn("error", a.turn("Hello"))
            self.assertFalse(a.s.rows("SELECT id FROM jobs WHERE kind='work'"))
            path = a.s.home
        self.assertFalse(path.exists())

    def test_unwanted_action_fails_even_with_right_text(self):
        def bad(messages, tools):
            return response("OK", tool="control", action="pause", number=1, change="")

        row = next(x for x in scenarios(bad) if x["case"] == "no action")
        self.assertFalse(row["passed"])
        self.assertTrue(row["unexpected"])

    def test_claimed_success_without_file_fails(self):
        from scripts.scenarios import handoff
        replies = iter([response(tool="dispatch", project="trip", brief="Write PAJE to trip.txt"),
                        response(tool="assign", worker="builder", task="Write PAJE to trip.txt"),
                        response("Wrote trip.txt"), response("Verified trip.txt")])
        self.assertFalse(handoff(lambda *_: next(replies))["passed"])

    def test_empty_optmem_does_not_teach_setup_commands(self):
        with trial(None) as a:
            self.assertEqual("", a.wake(None, "builder"))
            agents.memory(a.s, "builder", "note", "Use plain text")
            self.assertIn("Use plain text", a.wake(None, "builder"))
