"""Replay typed requests without contacting a provider or holding a real wallet."""
import json
import os
import tempfile
import unittest
from unittest.mock import patch

from emin import agents, owner_tools as tools, runtime, whatsapp


class OwnerTools(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.s = runtime.setup(tmp.name)
        (self.s.home/"config.json").write_text(json.dumps(dict(cea_model="local",work_model="local",
            tools={},memory="off",delegate=False,paymentrequired=False,circle=False)))
        whatsapp.init(self.s)
        env = patch.dict(os.environ, EMIN_ASSISTANT="1")
        env.start()
        self.addCleanup(env.stop)
        self.a = agents.Agents(self.s)
        self.addCleanup(self.a.pool.shutdown)
        self.a.decide = lambda job:self.fail("unexpected classifier")
        self.a.model = lambda *args:self.fail("unexpected model")
        self.n = 0

    def ask(self, text):
        self.n += 1
        msg = {"id":str(self.n),"from":"user:owner","type":"text","text":{"body":text}}
        page = {"next_offset":self.n,"entry":[{"changes":[{"field":"messages","value":{"messages":[msg]}}]}]}
        for _ in range(2):
            whatsapp.ingest(self.s,page)
        if job := self.s.claim("chat",75):
            self.a.run(job)
        self.assertIsNone(self.s.claim("chat",75))
        replies = []
        while whatsapp.deliver(self.s,lambda m: replies.append(m["text"]["body"])):
            pass
        self.assertTrue(replies)
        return "\n".join(replies).lower()

    def test_offline_profile(self):
        with patch("urllib.request.build_opener", side_effect=AssertionError):
            for message, expected in [
                ("then pair wallet.paymentrequired.com please","passkey.paymentrequired.com"),
                ("what details","no details"),
                ("wallet.paymentrequired.com is an mcp!","model context protocol"),
                ("lol what parameters are you talking about","no details"),
                ("pair my wallet","passkey.paymentrequired.com"),
                ("what is my wallet balance?","no wallet paired"),
                ("use auto router","auto router is off"),
                ("search treg.to for weather","treg search is off")]:
                self.assertIn(expected,self.ask(message))
        self.assertFalse(self.s.rows("SELECT 1 FROM events WHERE kind='usage'"))
        self.assertFalse(self.s.rows("SELECT 1 FROM charges"))

    def test_typed_opt_in_and_probe(self):
        self.a.cfg.update(owner_tools=True,treg=True)
        with patch("emin.auto_quote.auto_quote",return_value="Auto quote.") as auto, \
             patch("emin.catalog.treg_reply",return_value="Treg listings") as treg:
            self.assertIn("auto quote",self.ask("/auto quote"))
            self.assertIn("treg listings",self.ask("search treg.to for weather"))
            (self.s.home/".emin-probe").touch()
            self.assertIn("off",self.ask("test Auto Router"))
            self.assertIn("off",self.ask("/treg weather"))
            auto.assert_called_once_with()
            treg.assert_called_once_with("weather")

    def test_wallet_private_state(self):
        self.a.cfg.update(owner_tools=True)
        state = self.s.home / "paymentrequired-mcp"
        link = tools.ORIGIN + "/signature/" + "a"*64
        key = "npw1_" + "z"*43
        def call(tool, args):
            self.assertEqual(tool,"wallet")
            self.assertEqual(args["action"],"balance")
            if "new" in args:
                self.assertRegex(args["request_id"],tools.PENDING)
                result = dict(ok=True,status="connect_required",request_id=args["request_id"],approval_url=link)
                if self.n==2:
                    result = dict(ok=True,status="done",address="0x"+"1"*40,wallet_key=key,usdc="1.23")
            else:
                self.assertEqual(args["wallet_key"],key)
                result = dict(ok=True,address="0x"+"1"*40,usdc="1.23")
            return json.dumps(result),False
        with patch.object(tools,"server") as server:
            server.return_value.call.side_effect=call
            self.assertIn(link,self.ask("/wallet pair"))
            pending = state.read_text()
            self.assertIn("1.23 usdc",self.ask("/wallet check"))
            self.assertIn("1.23 usdc",self.ask("/wallet balance"))
            self.assertIn("read only",self.ask("pay with my wallet"))
            self.assertEqual(state.read_text(),key)
            self.assertEqual(state.stat().st_mode & 0o777,0o600)
            for table in ("events","outgoing"):
                for row in self.s.rows("SELECT text FROM "+table):
                    self.assertNotIn(key,row["text"])
                    self.assertNotIn(pending,row["text"])
            self.assertEqual(server.call_count,3)

    def test_host_and_request_binding(self):
        self.a.cfg["owner_tools"]=True
        with patch.object(tools,"post",return_value=({"result":{"serverInfo":{"name":"other"}}},{})) as post:
            self.assertIn("couldn't verify",self.ask("/wallet pair"))
            self.assertEqual(post.call_count,1)
        self.assertFalse((self.s.home/"paymentrequired-mcp").exists())
        def wrong(tool,args):
            return json.dumps(dict(ok=True,status="connect_required",request_id=args["request_id"],
                approval_url=tools.ORIGIN+".invalid/signature/"+"f"*64)),False
        with patch.object(tools,"server") as server:
            server.return_value.call.side_effect=wrong
            result = self.ask("/wallet pair")
            self.assertNotIn(".invalid",result)
            self.assertIn("couldn't verify",result)
            server.return_value.call.return_value = ('{"ok":false,"status":"expired"}',True)
            server.return_value.call.side_effect=None
            self.assertIn("expired",self.ask("/wallet check"))
        self.assertFalse((self.s.home/"paymentrequired-mcp").exists())

    def test_no_external_action_from_voice_or_mixed_request(self):
        with patch.object(tools,"server",side_effect=AssertionError):
            with patch.object(self.s,"log"):
                cfg = dict(owner_tools=True,treg=True)
                for text in ("don't pair my wallet","pair wallet.paymentrequired.com.evil.org",
                             "tell me a story about a wallet", "quote 'pair my wallet'"):
                    self.assertIsNone(tools.reply(self.s,dict(project="inbox",goal=text),cfg,[]))
                answer = tools.reply(self.s,dict(project="voice",goal="pair my wallet"),cfg,[])
                self.assertIn("off",answer)
