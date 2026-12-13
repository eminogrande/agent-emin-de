"""Replay typed requests without contacting a provider or holding a real wallet."""
import io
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

    def rpc(self, *, profile=tools.EXPECTED, actions=None, extra=(), cursor=None, legacy=False, writable=False, unknown=False):
        schema = {"type":"object","required":["action"],"additionalProperties":False,
                  "properties":{"action":{"enum":["balance","history"] if actions is None else actions},
                                "wallet_key":{"type":"string"},"request_id":{"type":"string"},"new":{"const":True}}}
        if writable:
            schema["additionalProperties"] = True
        if unknown:
            schema["properties"]["send"] = {"type":"string"}
        menu = {"tools":[{"name":"wallet","inputSchema":schema}, *extra]}
        if cursor is not None:
            menu["nextCursor"] = cursor
        def respond(body, headers):
            method = body["method"]
            if method=="initialize":
                hello = {"protocolVersion":"2025-06-18","serverInfo":{"name":"paymentrequired-wallet"},
                         "capabilities":{"tools":{},"experimental":{"paymentrequired.agentGrant":profile}}}
                if legacy:
                    hello["instructions"] = "Other wallet setup"
                if profile is None:
                    del hello["capabilities"]["experimental"]
                result = hello
            elif method=="notifications/initialized":
                return {}, {}
            elif method=="tools/list":
                result = menu
            elif method=="tools/call":
                result = {"structuredContent":{"ok":True,"status":"done","history":[{"status":"done"}]}}
            else:
                self.fail(method)
            return {"jsonrpc":"2.0","id":body["id"],"result":result}, {}
        return respond

    def test_real_mcp_handshake_sends_key_only_after_read_only_tool_check(self):
        self.a.cfg["owner_tools"] = True
        token = "npw1_" + "z"*43
        tools.save(self.s.home/"paymentrequired-mcp",token)
        profile = {"rpId":"paymentrequired.com","origin":"https://passkey.paymentrequired.com",
                   "cosigner":"AgentCosigner"}
        seen = []
        def transport(req,timeout):
            self.assertEqual(req.full_url,"https://wallet.paymentrequired.com/mcp")
            self.assertEqual(req.get_method(),"POST")
            self.assertNotIn(token,str(req.headers))
            body = json.loads(req.data)
            seen.append(body["method"])
            if body["method"]=="tools/call":
                self.assertEqual(body["params"],{"name":"wallet","arguments":{"action":"history","wallet_key":token}})
            else:
                self.assertNotIn(token,str(body))
            data,_ = self.rpc(profile=profile)(body,req.headers)
            response = io.BytesIO(json.dumps(data).encode() if data else b"")
            response.headers = {"Content-Type":"application/json"}
            return response
        with patch.object(tools.urllib.request,"build_opener") as client:
            client.return_value.open.side_effect = transport
            self.assertIn("1 completed",self.ask("/wallet history"))
            self.assertTrue(all(call.args==(tools.pay.Direct,) for call in client.call_args_list))
        self.assertEqual(seen,["initialize","notifications/initialized","tools/list","tools/call"])

    def test_legacy_or_mixed_services_never_receive_pending_or_linked_secrets(self):
        state = self.s.home / "paymentrequired-mcp"
        for token in ("a"*64, "npw1_"+"b"*43):
            tools.save(state,token)
            for case in ({"profile":None},{"profile":dict(tools.EXPECTED,rpId="wallet.paymentrequired.com")},
                         {"profile":dict(tools.EXPECTED,origin="https://wallet.paymentrequired.com")},
                         {"profile":dict(tools.EXPECTED,cosigner="other")},
                         {"actions":["balance","history","send"]},{"actions":["balance"]},
                         {"actions":["balance","balance","history"]},{"actions":"balance"},
                         {"extra":[{"name":"wallet"}]},{"extra":[{"name":"pay"}]},{"cursor":"more"},{"cursor":""},
                         {"legacy":True},{"writable":True},{"unknown":True}):
                with self.subTest(case=case), patch.object(tools,"post",side_effect=self.rpc(**case)) as post:
                    self.assertEqual(tools.wallet(self.s.home,"balance"),tools.DOWN)
                    self.assertNotIn(token,str(post.call_args_list))
                    self.assertNotIn("tools/call",str(post.call_args_list))
                    self.assertEqual(state.read_text(),token)

    def test_only_bound_passkey_approval_is_displayed(self):
        pending = "b"*64
        state = self.s.home/"paymentrequired-mcp"
        tools.save(state,pending)
        valid = "https://passkey.paymentrequired.com/signature/"+"a"*64
        for link, request_id in [(valid,"c"*64),(valid+"?redirect=other",pending),(valid+"#x",pending),
                 (valid.replace("passkey.","wallet."),pending),(valid.replace("a"*64,pending),pending),
                 (valid.replace("https:","http:"),pending),(valid.replace("/signature/","/wallet/"),pending)]:
            result = dict(ok=True,status="connect_required",request_id=request_id,approval_url=link)
            with self.subTest(link=link), patch.object(tools,"server") as server:
                server.return_value.call.return_value = json.dumps(result),False
                self.assertEqual(tools.wallet(self.s.home,"balance"),tools.DOWN)
                self.assertEqual(state.read_text(),pending)

    def test_mcp_link_is_informational_and_only_wallet_host_routes_pairing(self):
        self.a.cfg["owner_tools"]=True
        with patch.object(tools,"wallet",return_value="Pairing requested.") as wallet:
            answer = self.ask("https://wallet.paymentrequired.com/mcp")
            self.assertIn("model context protocol",answer)
            self.assertIn("passkey.paymentrequired.com",answer)
            wallet.assert_not_called()
            self.assertIn("pairing requested",self.ask("pair https://wallet.paymentrequired.com/mcp please"))
            wallet.assert_called_once_with(self.s.home,"pair")

    def test_no_external_action_from_voice_or_mixed_request(self):
        with patch.object(tools,"server",side_effect=AssertionError):
            with patch.object(self.s,"log"):
                cfg = dict(owner_tools=True,treg=True)
                for text in ("don't pair my wallet","pair wallet.paymentrequired.com.evil.org",
                             "pair https://passkey.paymentrequired.com/wallet/mcp",
                             "pair passkey.paymentrequired.com/mcp", "pair https://wallet.paymentrequired.com/mcp?x=1",
                             "tell me a story about a wallet", "quote 'pair my wallet'"):
                    self.assertIsNone(tools.reply(self.s,dict(project="inbox",goal=text),cfg,[]))
                answer = tools.reply(self.s,dict(project="voice",goal="pair my wallet"),cfg,[])
                self.assertIn("off",answer)
