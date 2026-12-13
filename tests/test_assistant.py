import json
import os
import tempfile
import unittest
from unittest.mock import patch

from emin import agents, metrics, runtime, voice, whatsapp
from scripts import assistant, inbox


class FakeModel:
    def fit(self, labels):
        self.labels = dict(labels)

    def suggest(self, text):
        return inbox.preview(text)


class PiAssistant(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, EMIN_ASSISTANT="1"))
        self.home = self.enterContext(tempfile.TemporaryDirectory())
        self.s = runtime.setup(self.home)
        (self.s.home/"config.json").write_text(json.dumps(dict(
            cea_model="local", memory="off", voice=True, delegate=False, paymentrequired=False)))
        self.a = agents.Agents(self.s)
        self.addCleanup(self.a.pool.shutdown)
        whatsapp.init(self.s)

    def message(self, text, ident="m", owner="user:me"):
        m = {"from":owner,"id":ident,"type":"text","text":{"body":text}}
        if text is None:
            m.update(type="audio", audio={"voice":True,"id":"recording"})
        whatsapp.ingest(self.s, {"next_offset":1,"entry":[{"changes":[
            {"field":"messages","value":{"messages":[m]}}]}]}, voice=True)

    def drain(self):
        messages = []
        while whatsapp.deliver(self.s,messages.append):
            self.assertLess(len(messages),10)
        return [m["text"]["body"] for m in messages]

    def test_short_chat_preserves_the_full_request_and_proposals(self):
        board=assistant.Board(self.s,FakeModel())
        question="How should we start?"
        message=question+" Review the wallet. Do not merge it. Maybe try Tarkh later."
        self.message(message)
        board.collect()
        answer="One. Two. Three. Four. Five. "+"Extra detail. "*16
        result={"choices":[{"message":{"content":answer},"finish_reason":"stop"}]}
        with patch("emin.pay.post",return_value=(result,{})) as post:
            job=self.s.claim("chat")
            self.a.run(job)
            self.assertEqual(post.call_count,1)
            data=post.call_args.args[4]
            self.assertEqual(data["max_tokens"],96)
            self.assertEqual(data["messages"][-1]["content"],question)
        out=self.drain()
        self.assertEqual(len(out),4)
        self.assertIn("review",out[0])
        self.assertIn("/more",out[-1])
        self.assertEqual(job["goal"],message)
        self.assertEqual(len(board.list()),3)
        self.assertIn(answer.strip(),self.s.rows("SELECT text FROM events WHERE kind='done'")[0]["text"])
        self.message("/more","read")
        self.assertIn("Three.",self.drain())
        self.assertIsNone(self.s.claim("chat"))
        self.message("/new","reset")
        self.drain()
        self.message("/more","cleared")
        self.assertEqual(self.drain(),["That’s everything I have."])
        self.assertFalse(self.s.rows("SELECT * FROM jobs WHERE kind='work'"))

    def test_limits_voice_length_and_model_receipts(self):
        self.a.assistant=False
        self.message("/new","owner")
        self.drain()
        for i,reason in enumerate(["stop","length"]):
            self.s.submit("voice","Test","chat",origin="wa:audio"+str(i))
            reply={"choices":[{"message":{"content":"word "*150},"finish_reason":reason}]}
            with patch("emin.pay.post",return_value=(reply,{})) as post:
                self.a.run(self.s.claim("chat"))
                self.assertEqual(post.call_count,1)
                self.assertEqual(post.call_args.args[4]["max_tokens"],96)
            out=self.drain()
            self.assertEqual(len(out),4)
            self.assertTrue(all(len(b)<=120 for b in out))
            self.assertIn("/more",out[-1])
            row=self.s.rows("SELECT text FROM events WHERE kind='usage' ORDER BY id DESC LIMIT 1")[0]
            self.assertEqual(json.loads(row["text"])["finish_reason"],reason)
        with self.s.db() as db:
            self.assertEqual(metrics.review(db)["counts"]["cutoffs"],1)

    def test_normal_and_partial_terminal_replies(self):
        for length,reason in [(320,"stop"),(512,"length")]:
            self.s.submit("inbox","Test","chat")
            response=dict(choices=[dict(message={"content":"a "*length},finish_reason=reason)],
                          usage={"completion_tokens":length})
            with patch("emin.pay.post",return_value=(response,{})) as post:
                job=self.s.claim("chat")
                self.a.run(job)
                self.assertEqual(post.call_count,1)
                self.assertEqual(post.call_args.args[4]["max_tokens"],512)
            done=self.s.rows("SELECT text FROM events WHERE job=? AND kind='done'",job["id"])
            self.assertEqual(len(done),1)
            self.assertEqual(done[0]["text"].endswith("[truncated]"),reason=="length")

    def test_hosted_reply_paged_without_a_second_inference(self):
        self.a.assistant=False
        self.a.cfg["cea_model"]="free"
        self.message("Hello")
        result=dict(choices=[dict(message={"content":"One. Two. Three. Four. Five."},finish_reason="stop")])
        with patch("emin.pay.post",return_value=(result,{})) as post:
            self.a.run(self.s.claim("chat"))
            self.assertEqual(self.drain(),["One.","Two.","Three.","Send /more for the rest."])
            self.message("/more","next")
            self.assertEqual(self.drain(),["Four.","Five."])
            self.assertIsNone(self.s.claim("chat"))
            self.assertEqual(post.call_count,1)
            self.assertEqual(post.call_args.args[4]["max_tokens"],240)

    def test_worker_report_uses_original_words_and_preserves_links(self):
        self.message("/new","owner")
        self.drain()
        self.s.submit("build","Check build",origin="wa:project")
        job=self.s.claim("work")
        link="https://example.org/review/"+("x"*128)
        result="Tests passed but deployment is blocked. Insert the card.\n\nMore details.\nNo changes.\n"+link
        self.s.finish(job,result)
        out=self.drain()
        self.assertEqual(out[0],"Tests passed but deployment is blocked.")
        self.assertEqual(len(out),4)
        self.message("/more","details")
        self.assertEqual(self.drain(),["No changes.",link])
        self.assertEqual(self.s.rows("SELECT text FROM events WHERE kind='done'")[0]["text"],result)
        self.assertIsNone(self.s.claim("chat"))

    def test_stats_switch_and_history(self):
        self.message("/stats on","toggle")
        self.drain()
        reply = dict(choices=[dict(message={"content":"Something</think>Hi!\n\nWhat’s up?"},finish_reason="stop")],
                     usage={"prompt_tokens":67,"completion_tokens":8},timings={"predicted_per_second":7.4})
        with patch("emin.pay.post",return_value=(reply,{})) as post:
            self.message("Hallo")
            self.assertEqual(self.drain(),[])
            self.a.run(self.s.claim("chat"))
            out=self.drain()
            self.assertEqual(len(out),2)
            self.assertEqual(out[0],"Hi!")
            self.assertIn("67 in / 8 out",out[1])
            self.assertIn("7.4 tok/s",out[1])
            with self.s.db() as db:
                report=metrics.review(db)
            self.assertEqual(report["counts"]["input"],67)
            self.assertEqual(report["calls"],{"local":1})
            self.assertNotIn("Hallo",str(report))
            self.message("/stats off","off")
            self.drain()
            self.message("Hi again","second")
            self.a.run(self.s.claim("chat"))
            self.assertNotIn("tok/s",str(post.call_args))
            self.assertEqual(self.drain(),["Hi!", "What’s up?"])

    def test_feedback_follows_delivery_and_chat_boundary(self):
        self.message("Ready?")
        self.s.finish(self.s.claim("chat"),"Yes")
        self.message("/feedback too soon","early")
        self.drain()
        self.message("/feedback missed the point","label")
        self.message("/feedback missed the point","label")
        self.message("/new","reset")
        self.message("/feedback old","old")
        self.assertIsNone(self.s.claim("chat"))
        rows=self.s.rows("SELECT j.goal,e.text FROM events e JOIN jobs j ON j.id=e.job WHERE e.kind='feedback'")
        self.assertEqual([(r["goal"],r["text"]) for r in rows],[("Ready?","missed the point")])

    def test_voice_is_chat_not_a_command(self):
        self.message("/new","owner")
        self.drain()
        self.message(None,"v")
        row = self.s.rows("SELECT * FROM wa_voice")[0]
        with patch("emin.voice.download",return_value=b"audio"), patch(
                "emin.voice.transcribe",return_value="/remind 1m 1 Pay now"):
            for _ in range(2):
                voice.process(self.s,None,None,row)
        with patch.object(self.a,"model",return_value={"content":"Did you mean a reminder?"}) as model:
            self.a.run(self.s.claim("chat"))
            self.assertEqual(model.call_args.args[-1],[])
            self.assertEqual(self.drain(),["Did you mean a reminder?"])
        self.assertFalse(self.s.rows("SELECT * FROM wa_reminders"))
        self.assertFalse(self.s.rows("SELECT * FROM charges"))
        self.assertIsNone(self.s.claim("chat"))

    def test_new_chat_during_voice_download(self):
        self.message("/new","owner")
        self.message(None,"v")
        row=self.s.rows("SELECT * FROM wa_voice")[0]
        self.message("/new","reset")
        with patch("emin.voice.download",return_value=b"x"), patch("emin.voice.transcribe",return_value="old"):
            voice.process(self.s,None,None,row)
        self.assertIsNone(self.s.claim("chat"))

    def test_memory_is_explicit_and_separate(self):
        board=assistant.Board(self.s,FakeModel())
        self.message("/remember My favourite tea is rooibos")
        self.message("/remember foreign","other","user:other")
        self.a.run(self.s.claim("chat"))
        self.assertEqual(self.drain(),["I’ll remember that."])
        self.message("/new","reset")
        self.drain()
        self.s=runtime.setup(self.home)
        self.message("/recall tea","recall")
        self.a.run(self.s.claim("chat"))
        self.assertEqual(self.drain(),["My favourite tea is rooibos"])
        board.collect()
        self.assertEqual(board.list(),[])
        self.assertIsNone(self.s.claim("chat"))

    def test_proposals_corrections_reboot_and_archive(self):
        self.message("Previous private conversation")
        self.s.finish(self.s.claim("chat"),"OK")
        self.drain()
        model=FakeModel()
        board=assistant.Board(self.s,model)
        for _ in range(2):
            self.message("Review the wallet. Do not merge it. Maybe try Tarkh.","work")
            board.collect()
        with patch("emin.pay.post",side_effect=AssertionError):
            self.a.run(self.s.claim("chat"))
        self.assertIn("review",self.drain()[0])
        self.assertFalse(self.s.rows("SELECT * FROM jobs WHERE kind='work'"))
        self.assertEqual(len(board.list()),2)
        self.assertEqual(model.labels,{})
        item=board.list()[-1]
        self.assertIn("Do not merge",item["text"])
        self.message("/inbox","read")
        self.assertIn("Review the wallet",self.drain()[0])
        board.edit(dict(item,op="teach",kind="question",project="Research",text="forged"))
        with self.assertRaises(ValueError):
            board.edit(dict(item,op="archive"))
        board=assistant.Board(runtime.setup(self.home),model)
        board.collect()
        self.assertEqual(model.labels,{item["text"]:"question"})
        self.assertEqual(board.list()[-1]["project"],"Research")
        board.edit(dict(board.list()[-1],op="archive"))
        self.assertEqual(len(board.list()),1)
        board.edit(dict(board.list(True)[0],op="restore"))
        self.assertEqual(len(board.list()),2)

    def test_bad_classification_cannot_supply_a_payment_receipt(self):
        board=assistant.Board(self.s,FakeModel())
        for i,claim in enumerate(["Sent €100 to your mom.", "I’ve paid the invoice.", "Ich habe das Geld überwiesen."]):
            self.message("Hello","claim"+str(i))
            board.collect()
            with patch.object(self.a,"model",return_value={"content":claim}):
                self.a.run(self.s.claim("chat"))
            self.assertIn("haven’t taken"," ".join(self.drain()))
        self.assertFalse(self.s.rows("SELECT * FROM charges"))
        self.assertEqual(len(self.s.rows("SELECT * FROM events WHERE kind='unverified'")),3)

    def test_failed_call_stays_readable(self):
        self.message("Hi")
        with patch("emin.pay.post",side_effect=TimeoutError):
            self.a.run(self.s.claim("chat"))
        out=self.drain()
        self.assertEqual(len(out),1)
        self.assertNotRegex(out[0],r"RuntimeError|#|received|configuration")
        self.assertEqual(len(whatsapp.bubbles("done","A\n\nB\n\nC\n\nD\n\nE")),4)
