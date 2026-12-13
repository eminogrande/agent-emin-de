from datetime import datetime, timezone
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from emin import agents, checkins, metrics, runtime, voice, whatsapp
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
            self.assertEqual(data["messages"][-1]["content"],message)
        out=self.drain()
        self.assertEqual(len(out),3)
        self.assertEqual(out[:3],["one","two","three"])
        self.assertNotIn("more",out[-1])
        self.assertEqual(job["goal"],message)
        self.assertEqual(len(board.list()),3)
        self.assertIn(answer.strip(),self.s.rows("SELECT text FROM events WHERE kind='done'")[0]["text"])
        self.message("more","read")
        self.assertIn("five",self.drain())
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
            self.assertEqual(len(out),3)
            self.assertTrue(all(len(b)<=120 for b in out))
            self.assertNotIn("more",out[-1])
            row=self.s.rows("SELECT text FROM events WHERE kind='usage' ORDER BY id DESC LIMIT 1")[0]
            self.assertEqual(json.loads(row["text"])["finish_reason"],reason)
        with self.s.db() as db:
            self.assertEqual(metrics.review(db)["finish_reasons"]["length"],1)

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
            self.assertEqual(self.drain(),["one","two","three"])
            self.message("/more","next")
            self.assertEqual(self.drain(),["four","five"])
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
        self.assertEqual(out[-1],"No changes.")
        self.assertEqual(self.drain(),[link])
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
            self.assertEqual(out[0],"hi")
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
            self.assertEqual(self.drain(),["hi", "what’s up?"])

    def local_turn(self, finish_reason, output):
        self.message("Tell me about blue", finish_reason)
        answer = " ".join(["blue"] * output)
        job = self.s.claim("chat")
        self.assertIsNotNone(job)
        reply = dict(choices=[dict(message={"content": answer}, finish_reason=finish_reason)],
                     usage={"prompt_tokens": 41, "completion_tokens": output},
                     timings={"predicted_per_second": 9.5})
        with patch("emin.pay.post", return_value=(reply, {})) as post:
            self.a.run(job)
            self.assertEqual(post.call_count, 1)
            body = post.call_args.args[4]
            self.assertEqual(body["max_tokens"], 96)
            self.assertNotIn("tools", body)
        done = self.s.rows("SELECT id,text FROM events WHERE job=? AND kind='done'", job["id"])
        self.assertEqual(len(done), 1)
        whatsapp.queue_reports(self.s)
        queued = self.s.rows("SELECT text,state FROM outgoing WHERE event=?", done[0]["id"])
        self.assertEqual([r["state"] for r in queued], ["queued"])
        # Replay historical 320/512 token responses as well as the shorter live limit.
        parts = self.drain()
        self.assertEqual(parts[0],queued[0]["text"])
        complete = []
        while parts:
            self.assertLessEqual(len(parts),4)
            self.assertTrue(all(len(part)<=120 for part in parts))
            complete.extend(parts)
            if not self.s.rows("SELECT event FROM wa_more WHERE event=?",done[0]["id"]):
                break
            self.assertLess(len(complete),50)
            self.message("/more",f"{finish_reason}-{output}-{len(complete)}")
            parts = self.drain()
        self.assertIsNone(self.s.claim("chat"))
        usage = [json.loads(r["text"]) for r in self.s.rows(
            "SELECT text FROM events WHERE job=? AND kind='usage'", job["id"])]
        self.assertEqual(len(usage), 1)
        row = usage[0]
        self.assertEqual((row["route"], row["model"], row["finish_reason"]),
                         ("local", self.a.cfg["local"]["model"], finish_reason))
        self.assertEqual((row["input"], row["output"]), (41, output))
        self.assertIsInstance(row["ms"], int)
        self.assertGreaterEqual(row["ms"], 0)
        self.assertNotIn("blue", json.dumps(row))
        self.assertEqual(done[0]["text"], answer + (" [truncated]" if finish_reason=="length" else ""))
        self.assertEqual(" ".join(complete), answer + ("…" if finish_reason=="length" else ""))

    def test_local_chat_marks_only_length_limited_replies(self):
        self.local_turn("stop", 320)
        self.local_turn("length", 512)
        with self.s.db() as db:
            report = metrics.review(db)
        self.assertEqual(report["turns"], 2)
        self.assertEqual(report["calls"], {"local": 2})
        self.assertEqual(report["finish_reasons"], {"stop": 1, "length": 1})
        self.assertEqual(report["counts"]["input"], 82)
        self.assertEqual(report["counts"]["output"], 832)
        self.assertNotIn("blue", str(report))

    def test_unknown_finish_reason_is_paused_without_partial_text(self):
        text = "A quiet harbor at dawn."
        self.message("Tell me something", "odd")
        job = self.s.claim("chat")
        reply = dict(choices=[dict(message={"content": text}, finish_reason="bogus")],
                     usage={"prompt_tokens": 7, "completion_tokens": 5})
        with patch("emin.pay.post", return_value=(reply, {})) as post:
            self.a.run(job)
            self.assertEqual(post.call_count, 1)
        self.assertEqual(self.drain(), ["I couldn’t finish that. I’ve paused it so we can check what happened."])
        self.assertFalse(self.s.rows("SELECT 1 FROM events WHERE job=? AND kind='done'", job["id"]))
        self.assertNotIn(text, str(self.s.rows("SELECT text FROM outgoing")))
        row = json.loads(self.s.rows(
            "SELECT text FROM events WHERE job=? AND kind='usage'", job["id"])[0]["text"])
        self.assertIsNone(row["finish_reason"])
        with self.s.db() as db:
            self.assertNotIn("bogus", metrics.review(db)["finish_reasons"])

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

    @unittest.skipUnless(shutil.which("ffmpeg"),"needs ffmpeg")
    def test_one_minute_boundary_without_network(self):
        path=self.s.home/"config.json"
        path.write_text(json.dumps(dict(cea_model="local",voice_url="http://127.0.0.1:9934")))
        def audio(seconds):
            return subprocess.check_output(["ffmpeg","-v","error","-f","lavfi","-i",
                "anullsrc=r=16000:cl=mono","-t",str(seconds),"-f","wav","pipe:1"])
        with patch("emin.voice.liquid",return_value="Example transcript") as decoder:
            self.assertEqual(voice.transcribe(self.s.home,audio(60)),"Example transcript")
            with self.assertRaises(voice.LongNote):
                voice.transcribe(self.s.home,audio(61))
            decoder.assert_called_once()

    def test_tool_questions_are_read_only_and_mixed_jobs_stay_in_chat(self):
        # Test delivery independently of the real E5 replay.
        labels = iter([('install', 'en'), ('web', 'en'), ('install', 'de'), ('chat', 'en')])
        self.a.decide = lambda job: next(labels)
        self.message("start a new chat")
        self.drain()
        with patch.object(self.a,"model",return_value={"content":"Which first?"}) as model:
            for i,(question,term) in enumerate([
                    ("Can you install tools?","install"),
                    ("Which tools do you have? Can you search the web?","web search"),
                    ("Kannst du Tools installieren?","link")]):
                self.s.submit("voice",question,"chat",origin="wa:menu"+str(i))
                self.a.run(self.s.claim("chat"))
                out=self.drain()
                self.assertEqual(len(out), 2 if term == "web search" else 3)
                self.assertTrue(out[0].endswith("?"))
                self.assertIn(term,out[-1])
            model.assert_not_called()
            self.message("Can you install tools and draft a note?","mixed")
            self.a.run(self.s.claim("chat"))
            model.assert_called_once()
            self.assertFalse(self.s.rows("SELECT * FROM charges"))

    def test_two_questions_get_a_capability_answer_and_only_one_chat_call(self):
        model = FakeModel()
        board = assistant.Board(self.s, model)
        model.decisions = unittest.mock.Mock()
        model.decisions.predict_with_language.side_effect = [("chat","en"), ("memory","en"), ("chat","en")]
        self.a.decide = board.decide
        self.message("Can you access my notes? Which planet is red?")
        with patch.object(self.a,"model",return_value={"content":"Mars"}) as chat, patch(
                "emin.agents.memory",side_effect=AssertionError):
            self.a.run(self.s.claim("chat"))
            replies = self.drain()
            self.assertIn("notes", replies[0])
            self.assertEqual(replies[-1], "mars")
            chat.assert_called_once()
            self.assertEqual(chat.call_args.args[2][-1]["content"], "Which planet is red?")
        self.assertFalse(self.s.rows("SELECT 1 FROM charges"))

    def test_disabled_queued_draft_is_never_announced_as_ready(self):
        self.message("Draft a blog post: A blue car")
        (self.s.home/"config.json").write_text(json.dumps({"features":{"drafts":"off"}}))
        with patch("emin.pay.post", side_effect=AssertionError):
            self.a.run(self.s.claim("local"))
        self.assertEqual(self.drain(), ["i couldn’t write that draft, it’s paused"])
        self.message("show me the full draft", "followup")
        self.assertIn("don’t have a finished draft", " ".join(self.drain()))

    def test_reminder_receipt_and_cancellation_when_disabled(self):
        self.message("/stats on")
        self.drain()
        self.message("/remind 1h 1 call home", "next")
        self.assertIn("/remind cancel 1", self.drain()[0])
        (self.s.home/"config.json").write_text(json.dumps({"features":{"reminders":False}}))
        self.message("/remind   cancel   1", "stop")
        self.assertIn("Cancelled", self.drain()[0])
        self.assertFalse(self.s.rows("SELECT 1 FROM wa_reminders WHERE due IS NOT NULL"))

    def test_suggested_name_needs_tool_context_and_never_becomes_a_tool(self):
        tags = iter(["install", "name", "chat", "tools", "chat", "name"])
        self.a.decide = lambda job: (next(tags), "en")
        before = (self.s.home/"config.json").read_bytes()
        with patch.object(self.a, "model", return_value={"content":"Hi there"}) as model, patch(
                "urllib.request.build_opener", side_effect=AssertionError):
            for i, (text, expected) in enumerate([
                    ("can you add tools now?", "can’t install"),
                    ("use robin for the name", "which service"),
                    ("robin", "link"),
                    ("i meant the IBAN tool", "isn’t connected"),
                    ("what can it do?", "euro account"),
                    ("start a new chat", "fresh chat"),
                    ("use robin for the name", "hi there")]):
                self.message(text, str(i))
                if job := self.s.claim("chat"):
                    self.a.run(job)
                out = " ".join(self.drain())
                self.assertIn(expected, out)
                self.assertNotIn("parameter", out)
            model.assert_called_once()
        self.assertEqual(before, (self.s.home/"config.json").read_bytes())
        self.assertFalse(self.s.rows("SELECT 1 FROM charges"))
        self.assertFalse(self.s.rows("SELECT 1 FROM events WHERE kind IN ('attempt','tool')"))
        self.assertFalse(self.s.rows("SELECT 1 FROM jobs WHERE kind!='chat'"))

    def test_local_model_cannot_confirm_an_unverified_installation(self):
        with patch.object(self.a,"model",return_value={"content":"Great, Marlin is now installed."}):
            self.message("marlin")
            self.a.run(self.s.claim("chat"))
            self.assertNotIn("installed", " ".join(self.drain()))
            self.assertTrue(self.s.rows("SELECT 1 FROM events WHERE kind='unverified'"))

    def test_installation_instructions_are_not_completion_claims(self):
        for i, text in enumerate(("After Python has been installed, run python --version.",
                                  "If the service has been connected, check its status.",
                                  "Run the checks once Python has been installed.")):
            with self.subTest(text=text), patch.object(self.a, "model", return_value={"content":text}):
                self.message("How do I check the version?", str(i))
                self.a.run(self.s.claim("chat"))
                self.assertIn(text.split(",")[-1].strip().rstrip(".").lower(), " ".join(self.drain()).lower())
                self.assertFalse(self.s.rows("SELECT 1 FROM events WHERE kind='unverified'"))

    def test_tool_link_followup_and_reset_are_local(self):
        before=(self.s.home/"config.json").read_bytes()
        with patch.object(self.a,"model",side_effect=AssertionError), patch(
                "urllib.request.build_opener",side_effect=AssertionError):
            for i,(text,expected) in enumerate([
                    ("can you use iban.paymentrequired.com tool?",["i found the IBAN tool, but it isn’t connected here",
                                                             "linking a euro account still needs a Nuri passkey"]),
                    ("can you install that tool please","linking a euro account still needs a Nuri passkey"),
                    ("what can it do?","it lets you open a euro account and send bank transfers"),
                    ("start a new chat","fresh chat, your notes and tasks are still here"),
                    ("can you install that tool please","which tool? send me the link")]):
                self.message(text,str(i))
                if job:=self.s.claim("chat"):
                    self.a.run(job)
                self.assertEqual(self.drain(),expected if isinstance(expected,list) else [expected])
        self.assertEqual(before,(self.s.home/"config.json").read_bytes())
        self.assertFalse(self.s.rows("SELECT 1 FROM charges"))
        self.assertFalse(self.s.rows("SELECT 1 FROM jobs WHERE kind!='chat'"))
        self.assertFalse(self.s.rows("SELECT 1 FROM events WHERE kind IN ('usage','attempt','tool')"))

    def test_tool_link_matches_only_known_endpoints(self):
        self.a.cfg.update(hub="https://tools.paymentrequired.com",tools={
            "private":{"url":"https://private.example.org/mcp","token":"secret"}})
        with patch.object(self.a,"model",side_effect=AssertionError):
            for i,(text,expected) in enumerate([
                    ("https://IBAN.paymentrequired.com/mcp/","IBAN tool"),
                    ("kannst du das iban.paymentrequired.com tool nutzen?","IBAN-Tool"),
                    ("https://private.example.org","configured"),
                    ("https://tools.paymentrequired.com/mcp","configured"),
                    ("https://vault.paymentrequired.com","Vault"),
                    ("https://treg.to/","treg"),
                    ("https://agents.circle.com/services","Circle"),
                    ("https://private.example.org/other","couldn’t match"),
                    ("can you connect it?","couldn’t match"),
                    ("http://iban.paymentrequired.com","couldn’t match"),
                    ("https://iban.paymentrequired.com.example.org","couldn’t match"),
                    ("https://iban.paymentrequired.com@evil.example/mcp","couldn’t match"),
                    ("https://iban.paymentrequired.com/mcp?auth=secret","couldn’t match"),
                    ("https://127.0.0.1/mcp","couldn’t match"),
                    ("https://iban.paymentrequired.com https://vault.paymentrequired.com","which tool")]):
                with self.subTest(text=text):
                    self.message(text,str(i))
                    self.a.run(self.s.claim("chat"))
                    out=self.drain()
                    self.assertEqual(len(out), 2 if expected.startswith("IBAN") else 1)
                    self.assertIn(expected,out[0])
                    self.assertNotIn("secret"," ".join(out))
        self.assertFalse(self.s.rows("SELECT 1 FROM charges"))

    def test_tool_link_ignores_ordinary_sentence_punctuation(self):
        with patch.object(self.a,"model",side_effect=AssertionError):
            for i,(text,expected) in enumerate([
                    ("can you use https://iban.paymentrequired.com please?","IBAN tool"),
                    ("can you use https://iban.paymentrequired.com, please?","IBAN tool"),
                    ("can you use iban.paymentrequired.com, please?","IBAN tool"),
                    ("kannst du das iban.paymentrequired.com, bitte nutzen?","IBAN-Tool"),
                    ("can you use https://iban.paymentrequired.com/other, please?","couldn’t match"),
                    ("can you use https://iban.paymentrequired.com/mcp?auth=secret, please?","couldn’t match"),
                    ("can you use https://iban.paymentrequired.com@evil.example/mcp, please?","couldn’t match")]):
                with self.subTest(text=text):
                    self.message(text,str(i))
                    self.a.run(self.s.claim("chat"))
                    out=self.drain()
                    self.assertEqual(len(out), 2 if expected.startswith("IBAN") else 1)
                    self.assertIn(expected,out[0])
                    self.assertNotIn("secret"," ".join(out))
        self.assertFalse(self.s.rows("SELECT 1 FROM charges"))

    def test_tool_link_voice_and_topic_change(self):
        self.message("start a new chat")
        self.drain()
        with patch.object(self.a,"model",return_value={"content":"Madrid."}) as model:
            self.s.submit("voice","can you use iban.paymentrequired.com?","chat",origin="wa:voice")
            self.a.run(self.s.claim("chat"))
            self.assertEqual(self.drain(),["you mean whether i can use the IBAN tool?",
                "i found the IBAN tool, but it isn’t connected here","linking a euro account still needs a Nuri passkey"])
            model.assert_not_called()
            self.message("What time is it in Madrid?","new")
            self.a.run(self.s.claim("chat"))
            self.assertEqual(self.drain(),["madrid"])
            self.message("can you install that tool please","old")
            self.a.run(self.s.claim("chat"))
            self.assertEqual(self.drain(),["which tool? send me the link"])
            self.message("Write a sentence about iban.paymentrequired.com","write")
            self.a.run(self.s.claim("chat"))
            self.assertEqual(model.call_count,2)
            self.assertNotIn("buybitcoin.paymentrequired.com",str(model.call_args))

    def test_voice_topic_and_answer_are_separate_without_an_extra_call(self):
        self.message("start a new chat")
        self.drain()
        text="Oh and can you explain my code and help with GitHub?"
        self.s.submit("voice",text,"chat",origin="wa:test")
        job=self.s.claim("chat")
        answer="I can explain a diff. I can explain a diff. Just ask."
        output=json.dumps(dict(topic_details="Coding and GitHub",answer=answer))
        result=dict(choices=[dict(message={"content":output},finish_reason="stop")])
        with patch("emin.pay.post",return_value=(result,{})) as post:
            self.a.run(job)
            self.assertEqual(self.drain(),["you mean coding and GitHub?","i can explain a diff"])
            self.assertEqual(post.call_count,1)
            data=post.call_args.args[4]
            self.assertIn(text,data["messages"][-1]["content"])
            self.assertNotIn("tools",data)
            self.assertEqual(data["response_format"]["type"],"json_schema")
            self.assertEqual(data["max_tokens"],96)
            self.message("show me the full text","full")
            self.assertEqual(self.drain(),[answer])
            self.assertEqual(job["goal"],text)
            self.message("hide voice previews","hide")
            self.drain()
            self.s.submit("voice","How about a second example?","chat",origin="wa:off")
            result["choices"][0]["message"]["content"]="Sure."
            self.a.run(self.s.claim("chat"))
            self.assertEqual(self.drain(),["sure"])
            data=post.call_args.args[4]
            self.assertNotIn("response_format",data)
            self.assertEqual(data["messages"][-1]["content"],"How about a second example?")
            self.assertNotIn("voice-topic",str(data))
            self.assertEqual(data["messages"][-2]["content"],answer)

    def test_owner_can_change_voice_style_without_affecting_text(self):
        self.message("start a new chat")
        self.drain()
        self.message("What is two plus two?","text")
        marker = "Keep the corrected date"
        (self.s.home/"VOICE.md").write_text(marker+"\nen = did you mean {topic}?")
        with patch.object(self.a,"model",return_value={"content":"Four."}) as model:
            self.a.run(self.s.claim("chat"))
            self.assertEqual(self.drain(),["four"])
            self.assertNotIn(marker,str(model.call_args))
            text="Compare trains and draft a note. Saturday instead of Friday. Don't book."
            board=assistant.Board(self.s,FakeModel())
            self.s.submit("voice",text,"chat",origin="wa:mixed")
            board.collect()
            model.return_value={"content":json.dumps(dict(topic_details="Saturday trains and a draft",answer="Which first?"))}
            self.a.run(self.s.claim("chat"))
            self.assertEqual(self.drain(),["did you mean saturday trains and a draft?","which first?"])
            self.assertIn(marker,str(model.call_args))
            self.assertEqual(model.call_count,2)
            self.assertIn("Don't book",str(board.list()))
            self.assertFalse(self.s.rows("SELECT 1 FROM jobs WHERE kind!='chat'"))
            self.assertFalse(self.s.rows("SELECT 1 FROM charges"))

    def test_voice_never_echoes_broken_json_or_accepts_an_action_claim(self):
        self.message("start a new chat")
        self.drain()
        for i,raw in enumerate(['{"topic_details":"hello",',json.dumps(dict(topic_details="Send money",answer="Sent €40."))]):
            self.s.submit("voice","unrelated question","chat",origin="wa:failure"+str(i))
            with patch.object(self.a,"model",return_value={"content":raw}):
                self.a.run(self.s.claim("chat"))
            out=self.drain()
            self.assertTrue(out)
            self.assertFalse(any(x in str(out) for x in ("topic","money","€40","unrelated question")))
        self.assertFalse(self.s.rows("SELECT * FROM charges"))

    def test_voice_access_uses_bridge_facts_and_keeps_mixed_questions(self):
        # Test delivery independently of the real E5 replay.
        labels = iter([('memory', 'en'), ('memory', 'de'), ('chat', 'en')])
        self.a.decide = lambda job: next(labels)
        self.message("start a new chat")
        self.drain()
        with patch.object(self.a,"model",return_value={"content":"Paris."}) as model:
            for i,text in enumerate(("Can you see my open tasks and saved notes?",
                                     "Kannst du meine offenen Aufgaben sehen?")):
                self.s.submit("voice",text,"chat",origin="wa:access"+str(i))
                self.a.run(self.s.claim("chat"))
                out=self.drain()
                self.assertEqual(len(out),2)
                self.assertIn("text message" if not i else "schreib mir",out[-1])
            model.assert_not_called()
            self.s.submit("voice","Can you read my memory? What is the capital of France?","chat",origin="wa:both")
            self.a.run(self.s.claim("chat"))
            model.assert_called_once()
            self.assertEqual(self.drain(),["paris"])

    def test_voice_recap_uses_recent_topics_only_until_reset(self):
        self.message("start a new chat")
        self.drain()
        for i,topic in enumerate(["unrelated","coding","saved notes"]):
            self.s.submit("voice","question","chat",origin="wa:past"+str(i))
            job=self.s.claim("chat")
            self.s.log(job,"voice-topic",topic)
            self.s.finish(job,"old answer")
            self.drain()
        with patch.object(self.a,"model",return_value={"content":"What would you like to discuss?"}) as model:
            self.s.submit("voice","Okay, can you give me a list of everything that we did today?",
                          "chat",origin="wa:recap")
            self.a.run(self.s.claim("chat"))
            self.assertEqual(self.drain(),["you mean a recap of our chat?","we talked about coding and saved notes"])
            model.assert_not_called()
            self.message("start a new chat","reset")
            self.drain()
            self.s.submit("voice","What did we talk about?","chat",origin="wa:fresh")
            self.a.run(self.s.claim("chat"))
            model.assert_called_once()
            self.assertNotIn("coding",str(model.call_args))
            self.assertNotIn("saved notes",str(self.drain()))

    def test_recap_list_has_no_preamble_or_paging_bubble(self):
        self.message("What did we discuss?")
        self.s.finish(self.s.claim("chat"),"Here's what we discussed:\n• Coding\n• Open tasks")
        self.assertEqual(self.drain(),["- Coding\n- Open tasks"])

    def test_voice_pages_and_transcript_questions_use_current_chat(self):
        self.message("Start a new chat","begin")
        self.drain()
        text = "My idea " + "word "*80 + "don't send it"
        self.s.submit("voice",text,"chat",origin="wa:spoken")
        job=self.s.claim("chat")
        self.s.log(job,"voice-topic","Hold the draft")
        self.s.finish(job,"Response: Yes — that's fine. Second. Third. Fourth.")
        page = self.drain()
        self.assertEqual(len(page),4)
        self.assertEqual(page,["you mean hold the draft?","yes, that's fine","second","third"])
        self.message("more","page")
        self.assertEqual(self.drain(),["fourth"])
        self.message("what did you hear?","transcript")
        self.assertFalse(self.drain())
        with patch.object(self.a,"model",return_value={"content":"You asked to hold the draft."}) as model:
            self.a.run(self.s.claim("chat"))
            self.assertEqual(self.drain(),["you asked to hold the draft"])
            self.assertIn("don't send it",str(model.call_args))
        self.message("hide voice previews","hide")
        self.drain()
        self.s.submit("voice","Something private","chat",origin="wa:v2")
        self.s.finish(self.s.claim("chat"),"Hi!")
        self.assertEqual(self.drain(),["hi"])
        self.message("/new","reset")
        self.drain()
        self.message("show my last transcript","old")
        self.assertFalse(self.drain())
        with patch.object(self.a,"model",return_value={"content":"Which message?"}) as model:
            self.a.run(self.s.claim("chat"))
            self.assertNotIn("Something private",str(model.call_args))
            self.assertEqual(self.drain(),["which message?"])

    def test_reset_drops_voice_completion_and_previews_from_previous_chat(self):
        self.message("start a new chat","begin")
        self.drain()
        self.s.submit("voice","private note","chat",origin="wa:speech")
        old=self.s.claim("chat")
        self.message("start a new chat","fresh")
        self.s.finish(old,"private answer")
        self.assertEqual(self.drain(),["fresh chat, your notes and tasks are still here"])
        self.message("more","more")
        self.assertNotIn("private",str(self.drain()))
        self.message("hello","hello")
        self.s.finish(self.s.claim("chat"),"Hi!")
        self.assertEqual(self.drain(),["hi"])

    def test_reset_discards_unsent_voice_bubbles_and_keeps_reminder(self):
        self.message("start a new chat","begin")
        self.drain()
        self.s.submit("voice","old transcript","chat",origin="wa:spoken")
        job=self.s.claim("chat")
        self.s.log(job,"voice-topic","old topic")
        self.s.finish(job,"Old answer. Second sentence.")
        sent=[]
        whatsapp.deliver(self.s,sent.append)
        self.assertIn("old topic",str(sent))
        self.message("show me the full text","old-answer")
        self.message("/remind 1m 1 water","timer")
        self.message("/new","fresh")
        with self.s.db(True) as db:
            db.execute("UPDATE wa_reminders SET due=1")
        out=self.drain()
        self.assertNotIn("old transcript",str(out))
        self.assertNotIn("old answer",str(out).lower())
        self.assertNotIn("second sentence",str(out))
        self.assertIn("water",out)

    def test_local_voice_keeps_the_last_correction_and_excludes_terminal(self):
        self.message("/new","owner")
        self.drain()
        self.s.submit("voice","Draft the post. "+"filler "*70+"Wait until Friday.","chat",origin="wa:spoken")
        self.s.finish(self.s.claim("chat"),"Friday it is.")
        self.s.submit("inbox","terminal secret","chat")
        self.s.finish(self.s.claim("chat"),"local only")
        self.message("Which day?","follow")
        with patch.object(self.a,"model",return_value={"content":"Response: Friday."}) as model:
            self.a.run(self.s.claim("chat"))
        prompt=model.call_args.args[2]
        self.assertNotIn("terminal secret",str(prompt))
        self.assertIn("Wait until Friday.",prompt[-3]["content"])
        self.assertLessEqual(len(prompt[-3]["content"]),320)
        self.assertEqual(self.drain()[-1],"friday")

    def test_private_review_request_is_never_restored(self):
        self.message("Write about /signature/example","private")
        job=self.s.claim("chat")
        self.s.log(job,"notice","review")
        self.s.finish(job,"Nothing has started.")
        self.drain()
        self.message("what did not start?","follow")
        with patch.object(self.a,"model",side_effect=AssertionError):
            self.a.run(self.s.claim("chat"))
        self.assertIn("which request",self.drain()[0].lower())

    def test_old_notice_keeps_the_owners_request(self):
        self.message("Write the Berlin article","article")
        job=self.s.claim("chat")
        self.s.log(job,"notice","review")
        self.s.finish(job,"Nothing has started.")
        self.drain()
        self.message("what did not start?","follow")
        with patch.object(self.a,"model",side_effect=AssertionError):
            self.a.run(self.s.claim("chat"))
        self.assertIn("Berlin article",self.drain()[0])
        self.assertFalse(self.s.rows("SELECT * FROM jobs WHERE kind!='chat'"))

    def clock(self, hour, day=13, minute=0):
        return patch("time.time",return_value=datetime(2026,12,day,hour,minute,tzinfo=timezone.utc).timestamp())

    def reviewed(self, text):
        board=assistant.Board(self.s,FakeModel())
        self.message(text,text)
        board.collect()
        self.s.finish(self.s.claim("chat"),"OK")
        self.drain()
        item=board.list()[0]
        board.edit(dict(item,op="teach",kind="task",priority="now",project="test"))
        return board

    def test_evening_memory_morning_inbox_restart_and_followup(self):
        with self.clock(19):
            self.message("check-ins in Europe/Berlin","zone")
            self.drain()
            checkins.tick(self.s)
            self.assertEqual(len(self.drain()),2)
            for text in ("diary: personal thought","tomorrow: draft the story"):
                self.message(text,text)
                self.a.run(self.s.claim("chat"))
                self.drain()
            self.reviewed("Review the wallet.")
            self.s.submit("blog","private work details",origin="wa:job")
            self.s.finish(self.s.claim("work"),"private output")
            self.assertEqual(self.drain(),["private output"])
            checkins.tick(self.s)
            self.assertFalse(self.drain())
        with self.clock(7,14):
            checkins.tick(self.s)
            self.s=runtime.setup(self.home)
            whatsapp.init(self.s)
            checkins.tick(self.s)
            out=self.drain()
            self.assertEqual(len(out),4)
            self.assertIn("draft the story",out[1])
            self.assertIn("wallet",out[2])
            self.assertIn("done",out[3])
            self.assertNotIn("private",str(out))
            self.assertNotIn("personal thought",str(out))
            self.message("what should I draft?","follow")
            with patch.object(self.a,"model",return_value={"content":"The story."}) as model:
                self.a.run(self.s.claim("chat"))
                self.assertIn("draft the story",str(model.call_args.args[2]))
                self.assertIn("OK",str(model.call_args.args[2]))
            self.drain()
            self.message("recall: personal thought","lookup")
            self.a.run(self.s.claim("chat"))
            self.assertIn("personal thought",self.drain()[0])
            self.assertFalse(self.s.rows("SELECT * FROM charges"))

    def test_silence_only_enriches_returning_message(self):
        with self.clock(2):
            self.message("check-ins in UTC")
            self.drain()
            self.reviewed("Review the wallet.")
            self.reviewed("Check the train tickets.")
            self.s.submit("blog","private work details",origin="wa:job")
            self.s.finish(self.s.claim("work"),"private output")
            self.drain()
        with self.clock(11,minute=59):
            checkins.tick(self.s)
            self.assertFalse(self.drain())
        with self.clock(12):
            self.s=runtime.setup(self.home)
            whatsapp.init(self.s)
            checkins.tick(self.s)
            self.message("hi","wrong","user:stranger")
            self.message("check-ins in UTC")
            self.assertFalse(self.drain())
            self.message("hey","back")
            self.message("hey","back")
            self.message("and?","again")
            with patch("emin.checkins.memory",return_value="#1 date diary private\n#2 date plan 2026-12-13 call Sam") as memo:
                with patch.object(self.a,"model",return_value={"content":"hey"}) as model:
                    self.a.run(self.s.claim("chat"))
                    messages=model.call_args.args[2]
                    self.assertIn("Open task: Check the train tickets",str(messages))
                    self.assertIn("call Sam",str(messages))
                    self.assertIn("blog done",str(messages))
                    self.assertNotIn("private",str(messages))
                    self.assertNotIn("Review the wallet",messages[1]["content"])
                    self.assertEqual(messages[-1]["content"],"hey")
                    self.assertNotIn("train tickets",messages[0]["content"])
                    self.assertFalse(model.call_args.args[3])
                    self.a.run(self.s.claim("chat"))
                    self.assertNotIn("Open task:",str(model.call_args.args[2]))
                    self.assertEqual(model.call_count,2)
                memo.assert_called_once()
            self.assertEqual(self.drain(),["hey","hey"])
            self.assertFalse(self.s.rows("SELECT * FROM events WHERE kind='brief-idle'"))

    def test_no_assumed_zone_voice_return_and_empty_preset(self):
        with self.clock(8):
            self.reviewed("Check tickets.")
            self.message("tomorrow: call Sam","plan")
            self.assertIn("time zone",self.drain()[0])
            checkins.tick(self.s)
            self.assertFalse(self.drain())
            self.assertFalse(self.s.rows("SELECT * FROM jobs WHERE project='remember'"))
        with self.clock(20):
            checkins.tick(self.s)
            self.assertFalse(self.drain())
            self.message(None,"spoken")
            self.s.submit("voice","hey","chat",origin="wa:spoken")
            job=self.s.claim("chat")
            self.assertIn("Check tickets",str(checkins.reflection(self.s,job)))
            (self.s.home/"skills/reflection/SKILL.md").write_text("invalid")
            self.assertFalse(checkins.reflection(self.s,job))
            checkins.tick(self.s)
            self.assertFalse(self.drain())

    def test_local_preset_controls_time_words_and_gap(self):
        file=self.s.home/"skills/reflection/SKILL.md"
        file.write_text(file.read_text().replace("morning = 8","morning = 11").replace(
            "good morning","hiya").replace("after = 10","after = 2"))
        with self.clock(8):
            self.message("check-ins in UTC")
            self.drain()
            self.reviewed("Review the wallet.")
            checkins.tick(self.s)
            self.assertFalse(self.drain())
        with self.clock(9,minute=59):
            self.message("hi","soon")
            job=self.s.claim("chat")
            self.assertFalse(checkins.reflection(self.s,job))
            self.s.finish(job,"hello")
            self.drain()
        with self.clock(11,minute=59):
            self.message("hey","late")
            job=self.s.claim("chat")
            self.assertIn("wallet",str(checkins.reflection(self.s,job)))
            checkins.tick(self.s)
            self.assertEqual(self.drain()[0],"hiya")
            self.message("stop return check-ins","stop")
            self.assertFalse(checkins.reflection(self.s,job))

    def test_upgrade_cancels_old_nudge_and_ignores_archived_task(self):
        with self.clock(1):
            board=self.reviewed("Check train tickets.")
            board.edit(dict(board.list()[0],op="archive"))
            with self.s.db(True) as db:
                eid=db.execute("INSERT INTO events(kind,text) VALUES('brief-idle','obsolete')").lastrowid
                db.execute("INSERT INTO outgoing(event,text,state) VALUES(?,'obsolete','queued')",(eid,))
        with self.clock(13):
            whatsapp.init(self.s)
            self.assertFalse(self.drain())
            self.message("hi","back")
            self.assertFalse(checkins.reflection(self.s,self.s.claim("chat")))

    def test_checkin_pause_resume_cancel_queued_and_expiry(self):
        with self.clock(8):
            self.message("check-ins in UTC")
            self.drain()
            checkins.tick(self.s)
            self.message("stop check-ins","stop")
            self.assertEqual(self.drain(),["check-ins paused"])
        with self.clock(20):
            whatsapp.init(self.s)
            checkins.tick(self.s)
            self.assertFalse(self.drain())
            self.message("resume evening check-ins","restart")
            self.drain()
            checkins.tick(self.s)
        with self.clock(23):
            self.assertFalse(self.drain())
        with self.clock(8,14):
            checkins.tick(self.s)
            self.assertFalse(self.drain())
        with self.clock(20,14):
            checkins.tick(self.s)
            self.assertEqual(len(self.drain()),2)

    def test_reminder_and_absent_memory_and_no_repeated_morning_task(self):
        with self.clock(7):
            self.message("check-ins in UTC")
            self.message("/remind 3h 1 call Sam","call")
            self.drain()
            self.reviewed("Review the wallet.")
        with self.clock(8), patch("emin.checkins.memory",side_effect=OSError):
            checkins.tick(self.s)
            out=self.drain()
            self.assertIn("call Sam",str(out))
            self.assertIn("wallet",str(out))
            self.assertLessEqual(len(out),4)
        with self.clock(18):
            checkins.tick(self.s)
            self.assertNotIn("wallet",str(self.drain()))

    def test_quiet_hours_and_unreviewed_items_stay_quiet(self):
        with self.clock(9):
            self.message("check-ins in UTC")
            self.drain()
            self.reviewed("Review the wallet.")
        with self.clock(19):
            checkins.tick(self.s)
            self.assertFalse(self.drain())
        with self.clock(6,14):
            self.message("start a new chat","back")
            self.drain()
        with self.clock(16,14):
            checkins.tick(self.s)
            self.assertFalse(self.drain())
            with self.s.db(True) as db:
                db.execute("DELETE FROM feedback")
        with self.clock(8,15):
            checkins.tick(self.s)
            self.assertNotIn("wallet",str(self.drain()))

    def test_pause_while_sending_prevents_brief_retry(self):
        from urllib.error import HTTPError
        for status in (429,503):
            with self.subTest(status=status), self.clock(20,day=13+(status==503)):
                self.message("check-ins in UTC","zone"+str(status))
                self.message("resume check-ins","resume"+str(status))
                self.drain()
                checkins.tick(self.s)
                def pause(_):
                    self.message("pause check-ins","pause"+str(status))
                    raise HTTPError("test",status,"retry",{},None)
                whatsapp.deliver(self.s,pause)
                self.assertEqual(self.drain(),["check-ins paused"])

    def test_restart_does_not_retry_a_checkin_with_uncertain_delivery(self):
        with self.clock(20):
            self.message("check-ins in UTC")
            self.drain()
            checkins.tick(self.s)
            with self.assertRaises(TimeoutError):
                whatsapp.deliver(self.s,lambda m: (_ for _ in ()).throw(TimeoutError()))
            self.s=runtime.setup(self.home)
            whatsapp.init(self.s)
            checkins.tick(self.s)
            self.assertEqual(self.drain(),["anything in mind for tomorrow?"])
            self.assertEqual(len(self.s.rows("SELECT id FROM outgoing WHERE state='unknown'")),1)

    def test_disabled_unowned_and_wrong_recipient(self):
        with self.clock(8):
            checkins.tick(self.s)
            self.assertFalse(self.drain())
            self.message("check-ins in UTC")
            self.drain()
            with patch.dict(os.environ, EMIN_ASSISTANT="0"):
                checkins.tick(self.s)
                self.assertFalse(self.drain())
            checkins.tick(self.s)
            with self.s.db(True) as db:
                db.execute("UPDATE wa SET owner='user:new'")
            self.assertFalse(self.drain())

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
            self.assertEqual(self.drain(),["did you mean a reminder?"])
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
        with patch.object(self.a,"model",return_value={"content":"I can review the text if you share it."}):
            self.a.run(self.s.claim("chat"))
        self.assertEqual(self.drain(),["i can review the text if you share it"])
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
        claims = ["Sent €100 to your mom.", "I’ve paid the invoice.", "Ich habe das Geld überwiesen.",
                  "Payment sent.", "Your payment was sent.", "Zahlung gesendet."]
        for i,claim in enumerate(claims):
            self.message("Hello","claim"+str(i))
            board.collect()
            with patch.object(self.a,"model",return_value={"content":claim}):
                self.a.run(self.s.claim("chat"))
            self.assertIn("haven’t taken"," ".join(self.drain()))
        self.assertFalse(self.s.rows("SELECT * FROM charges"))
        self.assertEqual(len(self.s.rows("SELECT * FROM events WHERE kind='unverified'")),len(claims))

    def test_classifier_cannot_suppress_an_answer(self):
        model=FakeModel()
        board=assistant.Board(self.s,model)
        for label in ("task","preference","change"):
            question="How many legs does a cat have?"
            model.suggest=lambda text: [inbox.card(text,label)]
            self.message(question,label)
            board.collect()
            with patch.object(self.a,"model",return_value={"content":"Four."}) as chat:
                self.a.run(self.s.claim("chat"))
                self.assertEqual(chat.call_args.args[2][-1]["content"],question)
                self.assertFalse(chat.call_args.args[3])
            self.assertEqual(self.drain(),["four"])
        self.assertEqual(len(board.list()),3)
        self.assertFalse(self.s.rows("SELECT * FROM jobs WHERE kind!='chat'"))

    def test_caption_limit_in_voice_and_text_without_guessing(self):
        # Test delivery independently of the real E5 replay.
        labels = iter([('vision', 'en'), ('vision', 'de'), ('vision', 'de'), ('chat', 'en')])
        self.a.decide = lambda job: next(labels)
        with patch.object(self.a, "model", side_effect=AssertionError):
            self.s.submit("voice","Can you process and understand images I send you?",
                          "chat",origin="wa:voice")
            self.a.run(self.s.claim("chat"))
            self.assertEqual(self.drain(),["you mean whether i can see the photo?","i can only read the caption"])
            for i, text in enumerate(("Kannst du Bilder sehen?", "Kannst du mein Foto hier anschauen?")):
                self.message(text, str(i))
                self.a.run(self.s.claim("chat"))
                self.assertEqual(self.drain(),["ich kann nur den Text zum Bild lesen"])
        # Don't consume a second request just because a turn mentions photos.
        text="Can you see pictures? Help me write a caption."
        self.message(text,"long")
        with patch.object(self.a,"model",return_value={"content":"What’s in the photo?"}) as model:
            self.a.run(self.s.claim("chat"))
            self.assertEqual(model.call_args.args[2][-1]["content"],text)

    def test_local_false_vision_claims_and_caption_distinction(self):
        for i,(raw,shown) in enumerate([
            ("Yes, I can see the image you shared.", "i can only read the caption"),
            ("Ja, ich kann die Bilder sehen, wenn du sie hier postest.", "ich kann nur den Text zum Bild lesen"),
            ("I can see the caption.", "i can see the caption"),
            ("Ich kann das Bild nicht sehen.", "ich kann das Bild nicht sehen")]):
            self.message("What did you get?",str(i))
            with patch.object(self.a,"model",return_value={"content":raw}):
                self.a.run(self.s.claim("chat"))
            self.assertEqual(self.drain(),[shown])

    def test_phone_labels_and_asides_are_plain_but_journal_is_exact(self):
        for i,(raw,shown) in enumerate([
            ("**Answer:** Yes — I can help.\n\n(What kind? Text or sketches?)",
             ["yes, I can help","what kind?","text or sketches?"]),
            ("Antwort: Der Termin ist um 10:30 (Berlin).",["der Termin ist um 10:30 (Berlin)"]),
            ("Answer: I can help with snacks (like fruit).",["i can help with snacks, like fruit"]),
            ("The answer: 4",["the answer: 4"])]):
            self.message("Hello",str(i))
            with patch.object(self.a,"model",return_value={"content":raw}):
                self.a.run(self.s.claim("chat"))
            self.assertEqual(self.drain(),shown)
            self.assertEqual(self.s.rows("SELECT text FROM events WHERE kind='done' ORDER BY id DESC")[0]["text"],raw)

    def test_photo_caption_is_local_chat_only_and_idempotent(self):
        self.message("Start a new chat")
        self.drain()
        def photo(mid,caption,who="user:me"):
            m={"from":who,"id":mid,"type":"image","image":{"id":"private","caption":caption}}
            whatsapp.ingest(self.s,{"next_offset":1,"entry":[{"changes":[
                {"field":"messages","value":{"messages":[m]}}]}]})
        photo("ignored","Bad sender","user:someone")
        photo("missing",None)
        self.assertIn("describe",self.drain()[0])
        for _ in range(2):
            photo("caption","/remember this is only a caption")
        job=self.s.claim("chat")
        self.assertEqual(job["project"],"caption")
        self.assertIsNone(self.s.claim("chat"))
        with patch.object(self.a,"model",return_value={"content":"What should I look for?"}) as model:
            self.a.run(job)
            model.assert_not_called()
        self.assertIn("can’t see",self.drain()[0])
        self.message("Answer the caption please","follow")
        with patch.object(self.a,"model",return_value={"content":"What should I look for?"}) as model:
            self.a.run(self.s.claim("chat"))
            self.assertIn("only a caption",str(model.call_args.args[2]))
            self.assertNotIn("private",str(model.call_args.args[2]))
            self.assertFalse(model.call_args.args[3])

    def test_explicit_spoken_style_note_commands_are_typed_only(self):
        for i,text in enumerate(("Remember this: I like short texts","Start a new chat","Recall: short texts")):
            self.message(text,str(i))
            if i!=1:
                self.a.run(self.s.claim("chat"))
            answer=self.drain()
        self.assertEqual(answer,["I like short texts"])

    def test_preference_gets_a_reply_and_does_not_write_memory(self):
        board=assistant.Board(self.s,FakeModel())
        self.message("Remember I like short replies.")
        board.collect()
        self.assertEqual(board.list()[0]["kind"],"preference")
        with patch.object(self.a,"model",return_value={"content":"**Sure** — short it is."}), \
                patch("emin.agents.memory",side_effect=AssertionError):
            self.a.run(self.s.claim("chat"))
        self.assertEqual(self.drain(),["sure, short it is"])

    def test_draft_is_private_until_requested_and_reset_clears_access(self):
        source = "Nothing has shipped yet. Do not publish."
        self.message("Draft a blog post: "+source)
        self.message("Draft a blog post: "+source)  # duplicate WhatsApp ID
        self.assertIsNone(self.s.claim("chat"))
        job=self.s.claim("local",135)
        self.assertEqual(job["goal"],source)
        self.assertIsNone(self.s.claim("local"))
        answer="I have a draft.\n\nNothing has shipped."
        result={"choices":[{"message":{"content":answer},"finish_reason":"stop"}]}
        with patch("emin.pay.post",return_value=(result,{})) as post:
            self.a.run(job)
            self.assertEqual(self.drain(),["Your draft is ready. It’s still private."])
            self.message("Show me the full draft.","full")
            self.assertEqual(self.drain(),[answer])
            self.assertTrue(post.call_args.args[3]["loopback"])
            self.assertNotIn("tools",post.call_args.args[4])
            self.assertEqual(post.call_count,1)
        self.message("/new","new")
        self.drain()
        self.message("Show me the full draft","after")
        self.assertEqual(self.drain(),["I don’t have a finished draft here."])
        self.assertFalse(self.s.rows("SELECT * FROM charges"))
        self.assertFalse(self.s.rows("SELECT * FROM jobs WHERE kind='work'"))

    def test_interrupted_draft_never_replays_an_older_one(self):
        self.message("Draft a blog post: first")
        self.s.finish(self.s.claim("local"),"Old text")
        self.drain()
        self.message("Blogentwurf: zweite Version", "second")
        result={"choices":[{"message":{"content":"Partial"},"finish_reason":"length"}]}
        with patch("emin.pay.post",return_value=(result,{})):
            self.a.run(self.s.claim("local"))
        self.assertIn("paused",self.drain()[0])
        self.message("Show me the full draft", "read")
        self.assertEqual(self.drain(),["I don’t have a finished draft here."])

    def test_chat_is_plain_but_full_text_keeps_source(self):
        self.message("What’s the update?")
        url="https://example.org/plan?id=a_b&price=-30"
        original="## **Friday** — _still open_\n1. €90–110\n• **Book** [here]("+url+")"
        self.s.finish(self.s.claim("chat"),original)
        self.assertEqual(self.drain(),["friday, still open","- €90-110\n- Book here",url])
        self.message("Give me the whole text","read")
        self.assertEqual(self.drain(),[original])

    def test_failed_call_stays_readable(self):
        self.message("Hi")
        with patch("emin.pay.post",side_effect=TimeoutError):
            self.a.run(self.s.claim("chat"))
        out=self.drain()
        self.assertEqual(len(out),1)
        self.assertNotRegex(out[0],r"RuntimeError|#|received|configuration")
        self.assertEqual(len(whatsapp.bubbles("done","A\n\nB\n\nC\n\nD\n\nE")),4)
