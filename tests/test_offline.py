import base64
import json
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

from emin import offline, runtime, whatsapp
from scripts.assistant import Board


class OfflineTools(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.s = runtime.setup(tmp.name)
        self.cfg = self.s.home / "config.json"
        self.cli = [sys.executable, "-m", "emin.offline", "--home", tmp.name]

    def test_cli_and_mcp_share_literal_memory_and_respect_only(self):
        data = '{"text":"Choose window seat 11A"}'
        saved = subprocess.check_output(self.cli + ["call", "memory.note", "-"], input=data, text=True)
        self.assertTrue(json.loads(saved)["saved"])
        requests = [
            ("initialize", {"protocolVersion":"2025-06-18"}),
            ("notifications/initialized", {}),
            ("tools/list", {}),
            ("tools/call", {"name":"memory.recall", "arguments":{"term":"11a"}}),
            ("tools/call", {"name":"memory.recall", "arguments":{"term":".*"}}),
            ("tools/call", {"name":"reminders.list"}),
            ("tools/call", {"name":"memory.note", "arguments":{"text":"skip", "path":"/etc/hosts"}}),
            ("tools/call", {"name":"memory.note", "arguments":{"text":"short note"}}),
        ]
        whatsapp.init(self.s)
        raw = "".join(json.dumps(dict(jsonrpc="2.0", method=m, params=p, **({"id":i} if i != 1 else {})))
                      + "\n" for i,(m,p) in enumerate(requests))
        out = subprocess.check_output(self.cli + ["--only", "memory", "mcp"], input=raw, text=True)
        hello, menu, recall, regex, denied, bad, saved = map(json.loads, out.splitlines())
        self.assertEqual(hello["result"]["protocolVersion"], "2025-06-18")
        self.assertEqual([r["name"] for r in menu["result"]["tools"]], ["memory.note", "memory.recall"])
        self.assertEqual(json.loads(recall["result"]["content"][0]["text"]), ["Choose window seat 11A"])
        self.assertEqual(json.loads(regex["result"]["content"][0]["text"]), [])
        self.assertEqual(denied["error"]["code"], -32602)
        self.assertEqual(bad["error"]["code"], -32602)
        self.assertEqual(saved["id"], 7)
        self.assertEqual(offline.call(self.s, "memory.recall", {"term":"short"}), ["short note"])

    def test_disabled_groups_and_no_implicit_home(self):
        self.cfg.write_text(json.dumps({"features":{"memory":False,"decisions":False,"discovery":False}}))
        self.assertEqual(list(offline.listing(self.s)), [])
        with self.assertRaises(ValueError):
            offline.call(self.s, "memory.note", {"text":"blocked"})
        self.assertFalse((self.s.home / "memory").exists())
        for args in ([], ["--home", str(self.s.home / "absent")]):
            self.assertNotEqual(subprocess.run(self.cli[:3]+args+["list"], capture_output=True).returncode, 0)
        self.assertFalse((self.s.home / "absent").exists())

    def test_only_the_note_body_can_match_and_separators_stay_in_the_record(self):
        from datetime import date
        value = "tea\u2028#tag"
        offline.call(self.s, "memory.note", {"text":value})
        for term in (str(date.today().year), "#0"):
            self.assertEqual(offline.call(self.s, "memory.recall", {"term":term}), [])
        self.assertEqual(offline.call(self.s, "memory.recall", {"term":"#tag"}), [value])

    def test_discovery_cli_and_mcp_only_read_public_descriptions(self):
        cli = self.cli + ["--only", "discovery"]
        by_name = json.loads(subprocess.check_output(cli + ["call", "discovery.lookup", '{"service":"iban"}']))
        self.assertEqual(by_name["name"], "IBAN")
        self.assertFalse(by_name["callable"])
        self.assertIn("euro account", by_name["purpose"])
        self.assertIn("passkey", by_name["next"])
        requests = [
            ("initialize", {}),
            ("tools/list", {}),
            ("tools/call", {"name":"discovery.lookup", "arguments":{"service":"https://iban.paymentrequired.com/mcp"}}),
            ("tools/call", {"name":"memory.note", "arguments":{"text":"no"}}),
        ]
        raw = "".join(json.dumps(dict(jsonrpc="2.0", method=m, params=p, id=i)) + "\n"
                      for i, (m, p) in enumerate(requests))
        out = subprocess.check_output(cli + ["mcp"], input=raw, text=True)
        _, menu, found, denied = map(json.loads, out.splitlines())
        self.assertEqual([r["name"] for r in menu["result"]["tools"]], ["discovery.lookup"])
        self.assertEqual(json.loads(found["result"]["content"][0]["text"]), by_name)
        self.assertEqual(denied["error"]["code"], -32602)
        self.assertFalse((self.s.home / "memory").exists())

    def test_discovery_refuses_lookalikes_and_keeps_owner_data_private(self):
        cfg = {"tools":{"mine":{"url":"https://hidden.example/mcp","token":"sensitive"}}}
        self.cfg.write_text(json.dumps(cfg))
        with patch("socket.create_connection", side_effect=AssertionError):
            for value in ["https://hidden.example/mcp", "almond", "https://iban.paymentrequired.com.fake.example",
                          "http://iban.paymentrequired.com", "https://iban.paymentrequired.com/mcp?key=sensitive"]:
                reply = offline.call(self.s, "discovery.lookup", {"service":value})
                self.assertFalse(reply["found"])
                self.assertNotIn("sensitive", str(reply))
            self.cfg.write_text(json.dumps({"features":{"discovery":"off"}}))
            with self.assertRaises(ValueError):
                offline.call(self.s, "discovery.lookup", {"service":"IBAN"})

    def test_location_filters_module_independently_and_never_switches_stores(self):
        from emin.agents import Agents
        from emin.catalog import Catalog
        whatsapp.init(self.s)
        for mode, local, hosted in [("local", True, False), ("hosted", False, True), ("both", True, True),
                                    ("off", False, False), ("typo", False, False), (False, False, False)]:
            cfg = dict(memory="hosted", hub="https://example.org",
                       features=dict(memory=mode, reminders="local", discovery="both"))
            self.cfg.write_text(json.dumps(cfg))
            with self.subTest(mode=mode), patch("emin.pay.post") as post:
                app = Agents(self.s)
                with app.pool:
                    self.assertEqual(app.mem, "hosted" if hosted else "off")
                    self.assertEqual(offline.available(self.s, "memory"), local)
                    self.assertTrue(offline.available(self.s, "reminders"))
                    catalog = Catalog(app.cfg)
                    self.assertEqual("memory.note" in catalog.local, hosted)
                    self.assertNotIn("tasks.create", catalog.local)
                    self.assertIn("github.review", catalog.local)
                    if local:
                        offline.call(self.s, "memory.note", {"text":"home only"})
                    else:
                        with self.assertRaises(ValueError):
                            offline.call(self.s, "memory.recall", {"term":"home"})
                    post.assert_not_called()
                    if hosted:
                        post.return_value = ({"text":"online"}, {})
                        self.assertEqual(app.memo({}, "cea", "recall", "test"), "online")
                        post.assert_called_once()
                        self.assertEqual(post.call_args.args[3], {"url":"https://example.org/v1/memory.recall","x402":True})
        self.cfg.write_text(json.dumps(dict(memory="off", hub="https://example.org",
            features=dict(memory="both", reminders="hosted", discovery="local"))))
        catalog = Catalog(json.loads(self.cfg.read_text()))
        self.assertNotIn("memory.note", catalog.local)
        self.assertIn("tasks.create", catalog.local)
        self.assertFalse(offline.available(self.s, "reminders"))
        with patch("urllib.request.build_opener", side_effect=AssertionError):
            self.assertEqual(catalog.discover("github"), "Online discovery is off.")

    def test_task_and_reminder_boundaries(self):
        whatsapp.init(self.s)
        board = Board(self.s, Mock())
        with self.s.db(True) as db:
            db.execute("UPDATE wa SET owner='user:one'")
            for owner, text in (("one","tea"), ("two","hidden")):
                whatsapp.reminder(db, "user:"+owner, "/remind 1m 1 "+text)
            db.executemany("""INSERT INTO suggestions(text,kind,priority,archived)
                           VALUES(?,'task','plan',?)""", [("one",0),("two",0),("archived",1)])
        self.assertEqual([r["text"] for r in offline.call(self.s,"reminders.list",{})], ["tea"])
        self.assertFalse(offline.call(self.s,"inbox.list",{}))
        board.edit(dict(board.list()[0], op="teach", project="Test"))
        self.assertEqual([r["text"] for r in offline.call(self.s,"inbox.list",{})], ["two"])
        self.assertEqual([r["text"] for r in offline.call(self.s,"inbox.list",{"status":"proposed"})], ["one"])
        self.assertEqual(len(offline.call(self.s,"inbox.list",{"status":"all"})), 2)

    @patch("emin.offline.shutil.which", return_value="/usr/bin/ffmpeg")
    @patch("emin.offline.voice.transcribe", return_value="local")
    def test_audio_only_no_path_or_remote(self, transcribe, which):
        audio = {"audio":base64.b64encode(b"demo").decode()}
        for on,host in [(False,"127.0.0.1"),(True,"example.org"),(True,"127.0.0.1")]:
            self.cfg.write_text(json.dumps({"voice":on,"voice_url":f"http://{host}:9000/v1/chat/completions"}))
            if not on or host != "127.0.0.1":
                with self.assertRaises(ValueError):
                    offline.call(self.s, "voice.transcribe", audio)
        for bad in ({"path":"x"}, {"audio":"bad!"}, {"audio":"A" * 5600000}):
            with self.assertRaises(ValueError):
                offline.call(self.s, "voice.transcribe", bad)
        self.assertEqual(offline.call(self.s, "voice.transcribe", audio), {"text":"local"})
        transcribe.assert_called_once_with(self.s.home,b"demo")

    def test_queue_and_cancel_owner_reminder_without_delivery(self):
        whatsapp.init(self.s)
        args = {"text":"rotate basil", "every":"2h", "count":3}
        with self.assertRaises(ValueError):
            offline.call(self.s, "reminders.create", args)
        with self.s.db(True) as db:
            db.execute("UPDATE wa SET owner='user:one'")
            whatsapp.reminder(db, "user:two", "/remind 1m 1 hidden")
        self.assertFalse(offline.call(self.s,"reminders.cancel",{"id":1})["cancelled"])
        for extra in ({"text":""}, {"every":"2m 1 bad"}, {"count":0}, {"count":True}, {"owner":"user:two"}):
            with self.assertRaises(ValueError):
                offline.call(self.s, "reminders.create", args | extra)
        created = offline.call(self.s, "reminders.create", args)
        entry, = offline.call(self.s, "reminders.list", {})
        self.assertEqual(entry["id"], created["id"])
        self.assertEqual(entry["remaining"],3)
        self.assertTrue(offline.call(self.s, "reminders.cancel", created)["cancelled"])
        self.assertFalse(offline.call(self.s, "reminders.list", {}))
        self.assertFalse(self.s.rows("SELECT * FROM outgoing"))
        self.cfg.write_text(json.dumps({"features":{"reminders":False}}))
        self.assertFalse(list(offline.listing(self.s, "reminders")))
        with self.assertRaises(ValueError):
            offline.call(self.s, "reminders.create", args)

    def test_decision_tool_is_optional_and_can_switch_off(self):
        model = Mock()
        model.predict_with_language.return_value = "web", "de"
        with patch("emin.offline.find_spec",return_value=True), patch("emin.offline.weights",return_value=self.s.home), \
                patch("emin.offline.classifier",return_value=model) as load:
            for name in ("model_quantized.onnx", "tokenizer.json"):
                (self.s.home/name).touch()
            args={"text":"Hast du Internet?"}
            self.assertEqual(offline.call(self.s,"decisions.classify",args,"decisions"), {"topic":"web","language":"de"})
            self.cfg.write_text(json.dumps({"features":{"decisions":False}}))
            self.assertEqual(list(offline.listing(self.s,"decisions")),[])
            with self.assertRaises(ValueError):
                offline.call(self.s,"decisions.classify",args)
            load.assert_called_once()

    def test_invalid_settings_cannot_enable_tools(self):
        for broken in ("", "null", '{"features":1}', '{"features":'):
            self.cfg.write_text(broken)
            self.assertFalse(list(offline.listing(self.s)))

    def test_switches_limit_advertising_and_inbox_collection(self):
        from emin import features
        whatsapp.init(self.s)
        board = Board(self.s, Mock())
        self.cfg.write_text(json.dumps({"features":{"drafts":False,"memory":False,"inbox":False,
                                                     "reminders":False,"decisions":False}}))
        self.s.submit("voice","A private draft","chat",origin="wa:sample")
        board.collect()
        self.assertEqual(board.decide({"goal":"Which tools are available?"}),("chat","en"))
        self.assertEqual(features.active_names(self.s,"en"),"check tool links")
        self.assertFalse(board.list())
        self.assertEqual([spec["name"] for spec in offline.listing(self.s)], ["discovery.lookup"])
        with self.assertRaises(ValueError):
            board.edit({})
        self.cfg.write_text("{}")
        board.collect()
        board.model.suggest.assert_not_called()
        self.assertIn("show tasks",features.active_names(self.s,"en"))
        self.assertFalse(self.s.rows("SELECT * FROM suggestions"))

    def test_live_sidecar_sees_only_running_phone_jobs(self):
        import os
        import threading
        from emin import features
        from scripts.assistant import local_server
        self.cfg.write_text(json.dumps({"features":{"inbox":False}}))
        model = Mock()
        model.decisions.predict_with_language.return_value = "tools", "de"
        board = Board(self.s,model)
        server = self.enterContext(local_server(board,0))
        thread = threading.Thread(target=server.serve_forever,args=(.01,),daemon=True)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(server.shutdown)
        self.enterContext(patch.dict(os.environ, EMIN_DECISION_PORT=str(server.server_port)))
        self.s.submit("inbox","Terminal input","chat")
        job = self.s.claim("chat")
        self.assertEqual(features.decision(job),("chat","en"))
        self.s.submit("voice","Welche Tools hast du?","chat",origin="wa:voice")
        job = self.s.claim("chat")
        self.assertEqual(features.decision(job),("tools","de"))
        path = self.s.home/"staged.json"
        path.write_text(json.dumps({"features":{"decisions":False,"inbox":False}}))
        path.replace(self.cfg)
        self.assertEqual(features.decision(job),("chat","en"))
        model.decisions.predict_with_language.assert_called_once_with("Welche Tools hast du?")
        self.assertFalse(self.s.rows("SELECT * FROM suggestions"))
        self.assertFalse(self.s.rows("SELECT * FROM charges"))
