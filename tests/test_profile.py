"""Inspect public setup without opening a wallet or publishing a new endpoint."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from emin import agents, links, offline, runtime, whatsapp


class Profile(unittest.TestCase):
    def setUp(self):
        tmp = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.dict(os.environ, EMIN_ASSISTANT="1"))
        self.s = runtime.setup(tmp)
        self.path = self.s.home / "config.json"
        self.cfg = dict(cea_model="local", memory="off", paymentrequired=False, delegate=False,
                        local={"model":"lfm3-1.7b-uncensored"}, tools={}, voice=False)
        self.path.write_text(json.dumps(self.cfg))
        whatsapp.init(self.s)
        with self.s.db(True) as db:
            db.execute("UPDATE wa SET owner='user:test'")
        self.app = agents.Agents(self.s)
        self.addCleanup(self.app.pool.shutdown)

    def ask(self, text, topic, voice=False):
        self.app.decide = lambda job: (topic, "en")
        self.s.submit("voice" if voice else "chat", text, "chat", origin="wa:"+text)
        self.app.run(self.s.claim("chat"))
        messages=[]
        while whatsapp.deliver(self.s, messages.append):
            pass
        return [m["text"]["body"] for m in messages]

    def test_status_rechecks_wallet_without_reading_the_file_or_calling_a_service(self):
        with patch.object(self.app, "model", side_effect=AssertionError), patch(
                "urllib.request.build_opener", side_effect=AssertionError):
            self.assertIn("LFM3 1.7B", self.ask("what model?", "setup")[0])
            self.assertIn("no wallet", self.ask("is there a wallet?", "wallet")[0])
            file = self.s.home / "wallets" / "cea"
            file.parent.mkdir(exist_ok=True)
            file.write_text("private dummy"*20)
            file.chmod(0o600)
            reply = self.ask("can i pay now?", "wallet", voice=True)
            self.assertEqual(len(reply),3)
            self.assertIn("wallet file", reply[1])
            self.assertIn("can’t make payments", reply[2])
            self.assertNotIn("private",str(reply))
            self.assertIn("off", self.ask("voice support?", "audio")[0])
            self.path.write_text(json.dumps(dict(self.cfg,features={"status":False})))
            self.assertIn("settings", self.ask("can you check pairing?", "wallet")[0])
            self.assertFalse(self.s.rows("SELECT 1 FROM charges"))
            self.assertFalse(self.s.rows("SELECT 1 FROM events WHERE kind IN ('usage','tool','attempt')"))

    def test_status_is_explicit_and_sanitized_over_cli_and_mcp(self):
        cli = [sys.executable,"-m","emin.offline","--home",str(self.s.home),"--only","status"]
        self.cfg.update(local={"model":"/private/device/secret.gguf"},features={"discovery":False},
                        voice=True, voice_url="http://127.0.0.1:19932/v1/chat/completions")
        self.path.write_text(json.dumps(self.cfg))
        self.assertFalse(any(t["name"]=="status.read" for t in offline.listing(self.s)))
        for only in (None,"memory","discovery"):
            with self.assertRaises(ValueError):
                offline.call(self.s, "status.read", {}, only)
        with patch("shutil.which",return_value="ffmpeg"):
            self.assertEqual(offline.call(self.s,"status.read",{},"status")["audio"], "loopback")
        raw = subprocess.check_output(cli + ["call","status.read","{}"],text=True)
        for term in ("private","secret","127.0","user:test","discovery"):
            self.assertNotIn(term,raw)
        self.assertIsNone(json.loads(raw)["model"])
        reqs = [("initialize",{}),("tools/list",{}),("tools/call",{"name":"status.read","arguments":{}})]
        frames = "".join(json.dumps(dict(jsonrpc="2.0",id=i,method=k,params=v))+"\n"
                         for i,(k,v) in enumerate(reqs))
        _,menu,result = [json.loads(line)["result"] for line in subprocess.check_output(
            cli+["mcp"],input=frames,text=True).splitlines()]
        self.assertEqual([x["name"] for x in menu["tools"]],["status.read"])
        self.assertEqual(json.loads(result["content"][0]["text"]), json.loads(raw))

    def test_retry_uses_last_service_only(self):
        with patch.object(self.app,"model",return_value={"content":"can you remind me what to try?"}) as model:
            for text in ["can you use the IBAN service?", "what about trying that service again?"]:
                out = self.ask(text,"retry" if "again" in text else "chat",voice=True)
                self.assertIn("IBAN",out[0])
                self.assertIn("isn’t connected",out[1])
            self.assertIn("couldn’t match",self.ask("https://signer.paymentrequired.com/mcp","chat")[0])
            self.assertNotIn("IBAN",self.ask("try that one","retry")[0])
            self.assertIn("Calls",self.ask("calls.paymentrequired.com","chat")[0])
            self.ask("how is the weather?", "chat")
            self.assertNotIn("Calls",self.ask("try it please","retry")[0])
            self.assertEqual(model.call_count,2)

    def test_only_latest_readout_enters_generation_and_journal_stays_intact(self):
        with patch.object(self.app, "model", return_value={"content":"a fresh topic"}) as call:
            self.ask("which model do you use?", "setup")
            self.ask("do you have a wallet?", "wallet")
            self.ask("tell me a joke", "chat")
            history = str(call.call_args.args[2])
            self.assertNotIn("LFM3", history)
            self.assertIn("no wallet",history)
            self.assertEqual(len(self.s.rows("SELECT 1 FROM events WHERE kind='capability'")),2)
            self.ask("another joke", "chat")
            self.assertIn("tell me a joke", str(call.call_args.args[2]))

    def test_public_directory_aliases_are_exact(self):
        self.assertTrue(links.MCP <= links.DIRECTORY.keys())
        for key in links.DIRECTORY:
            self.assertEqual(links.lookup("https://"+key+"/mcp")["found"],key in links.MCP)
        with patch.object(self.app, "model", return_value={"content":"general answer"}) as model:
            for text in ["what is an IBAN?", "write a story about the IBAN tool", "what is bitcoin?"]:
                self.assertEqual(self.ask(text, "chat"), ["general answer"])
            self.assertEqual(model.call_count,3)
