"""Replay typed requests without contacting a provider or holding a real wallet."""
import io
import json
import os
import socket
import ssl
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from emin import agents, owner_tools as tools, runtime, whatsapp


class OwnerTools(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.s = runtime.setup(tmp.name)
        tools.save(self.s.home/"paymentrequired-wallet-ip","100.64.0.10\n")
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
        with patch("urllib.request.build_opener", side_effect=AssertionError), \
             patch.object(tools,"WalletConnection",side_effect=AssertionError):
            for message, expected in [
                ("then pair wallet.paymentrequired.com please","passkey.paymentrequired.com"),
                ("what details","no details"),
                ("wallet.paymentrequired.com is an mcp!","passkey.paymentrequired.com"),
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

    def test_conversation_resumes_one_grant_without_commands(self):
        self.a.cfg["owner_tools"]=True
        state = self.s.home/"paymentrequired-mcp"
        link = tools.ORIGIN + "/signature/" + "b"*64
        key = "npw1_" + "k"*43
        def answer(name,args):
            self.assertEqual(name,"wallet")
            self.assertEqual(args["action"],"balance")
            if "new" in args:
                self.assertEqual(args["request_id"],state.read_text())
                if self.n<4:
                    return json.dumps(dict(ok=True,status="connect_required",
                        request_id=args["request_id"],approval_url=link)),False
            else:
                self.assertEqual(args["wallet_key"],key)
            return json.dumps(dict(ok=True,status="done",address="0x"+"1"*40,wallet_key=key,usdc="1.23")),False
        with patch.object(tools,"server") as server:
            server.return_value.call.side_effect=answer
            first=self.ask("can you use the wallet tool and we check my balance")
            self.assertIn(link,first)
            self.assertNotIn(" /wallet",first)
            pending=state.read_text()
            self.assertNotIn(link,self.ask("you can not use wallet.paymentrequired.com"))
            self.assertEqual(server.call_count,1)
            self.assertIn(link,self.ask("connect it"))
            self.assertEqual(pending,state.read_text())
            self.assertIn("1.23 usdc",self.ask("done"))
            self.assertIn("1.23 usdc",self.ask("what’s my wallet balance?"))
            self.assertEqual(state.read_text(),key)
            self.assertEqual(server.call_count,4)

    def test_wallet_link_and_context(self):
        self.a.cfg["owner_tools"]=True
        with patch.object(tools,"wallet",return_value="Approval pending") as call:
            for text in ("wallet.paymentrequired.com","https://wallet.paymentrequired.com/mcp",
                         "please use this wallet","connect it","I approved it","check my balance"):
                self.assertIn("approval pending",self.ask(text))
                call.assert_called_with(self.s.home,"balance" if text=="I approved it" else "pair")
            self.assertEqual(call.call_count,6)
        for text in ("connect it","done","never connect it","read https://example.org/wallet",
                     "https://wallet.paymentrequired.com.evil.example/mcp","translate connect my wallet",
                     "I use a leather wallet","why is my wallet missing"):
            self.assertIsNone(tools.wallet_intent(text.casefold(),False),text)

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
        def respond(ip, body, headers):
            self.assertEqual(str(ip),"100.64.0.10")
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
        def transport():
            ip, = client.call_args.args
            method, path, payload, headers = client.return_value.request.call_args.args
            self.assertEqual(method,"POST")
            self.assertEqual(path,"/mcp")
            self.assertNotIn(token,str(headers))
            body = json.loads(payload)
            seen.append(body["method"])
            if body["method"]=="tools/call":
                self.assertEqual(body["params"],{"name":"wallet","arguments":{"action":"history","wallet_key":token}})
            else:
                self.assertNotIn(token,str(body))
            data,_ = self.rpc(profile=profile)(ip,body,headers)
            response = io.BytesIO(json.dumps(data).encode() if data else b"")
            response.status = 200 if data else 202
            response.headers = {"Content-Type":"application/json"}
            return response
        with patch.object(tools,"WalletConnection") as client:
            client.return_value.getresponse.side_effect = transport
            self.assertIn("1 completed",self.ask("/wallet history"))
            self.assertEqual(client.return_value.close.call_count,4)
        self.assertEqual(seen,["initialize","notifications/initialized","tools/list","tools/call"])

    def test_bad_ip_or_unsafe_pin_stops_before_network_and_preserves_state(self):
        path = self.s.home/"paymentrequired-wallet-ip"
        state = self.s.home/"paymentrequired-mcp"
        token = "npw1_" + "z"*43
        tools.save(state,token)
        with patch.object(tools,"WalletConnection",side_effect=AssertionError), \
             patch.object(socket,"getaddrinfo",side_effect=AssertionError):
            path.unlink()
            self.assertEqual(tools.wallet(self.s.home,"pair"),tools.DOWN)
            for invalid in ("", "a"*41, "https://100.64.0.10", "100.64.0.10:443", "127.0.0.1", "::1",
                            "0.0.0.0","::","169.254.10.2","fe80::1","240.0.0.1","255.255.255.255",
                            "224.0.0.1","ff02::1","192.0.2.1","198.51.100.1","203.0.113.1","198.18.0.1",
                            "2001:db8::1","3fff::1","2002::1","::ffff:127.0.0.1","fd00::1%eth0","FD00::1",
                            "100.064.0.10"," 10.0.0.1","10.0.0.1\r\n","10.0.0.1\n\n","10.0.0.1\n10.0.0.2",
                            "wallet.paymentrequired.com","𝟙.0.0.1","fd00:0:0:0:0:0:0:1"):
                with self.subTest(invalid=invalid):
                    tools.save(path,invalid)
                    self.assertEqual(tools.wallet(self.s.home,"balance"),tools.DOWN)
            tools.save(path,"10.0.0.1")
            for mode in (0o400,0o644,0o660,0o700):
                path.chmod(mode)
                self.assertEqual(tools.wallet(self.s.home,"balance"),tools.DOWN)
            path.chmod(0o600)
            with patch.object(tools.os,"geteuid",return_value=-1):
                self.assertEqual(tools.wallet(self.s.home,"balance"),tools.DOWN)
            other = self.s.home/"other"
            os.link(path,other)
            self.assertEqual(tools.wallet(self.s.home,"balance"),tools.DOWN)
            path.unlink()
            path.symlink_to(other)
            self.assertEqual(tools.wallet(self.s.home,"balance"),tools.DOWN)
            path.unlink()
            os.mkfifo(path,0o600)
            self.assertEqual(tools.wallet(self.s.home,"balance"),tools.DOWN)
            self.assertEqual(state.read_text(),token)

    def test_canonical_pins_and_single_direct_tcp_peer(self):
        for text in ("10.2.3.4","172.31.0.1","192.168.2.1","100.64.0.1","100.127.255.254",
                     "fd00::1","fc00::2","1.1.1.1","2606:4700:4700::1111"):
            with self.subTest(ip=text):
                tools.save(self.s.home/"paymentrequired-wallet-ip",text)
                ip = tools.wallet_ip(self.s.home)
                self.assertEqual(str(ip),text)
                with patch.object(socket,"getaddrinfo",side_effect=AssertionError), \
                     patch.object(socket,"socket") as sock:
                    raw = sock.return_value.__enter__.return_value
                    raw.connect.side_effect = TimeoutError()
                    self.assertEqual(tools.wallet(self.s.home,"pair"),tools.DOWN)
                    sock.assert_called_once_with(socket.AF_INET if ip.version==4 else socket.AF_INET6,socket.SOCK_STREAM)
                    raw.connect.assert_called_once_with((text,443))
        self.assertFalse((self.s.home/"paymentrequired-mcp").exists())

    def test_local_tls_requires_the_wallet_certificate_and_sends_wallet_host(self):
        try:
            from cryptography import x509
            from cryptography.hazmat.primitives import hashes, serialization
            from cryptography.hazmat.primitives.asymmetric import ec
        except ImportError:
            self.skipTest("TLS rehearsal uses the optional signer test dependencies")
        host = "wallet.paymentrequired.com"
        key = ec.generate_private_key(ec.SECP256R1())
        keyfile = self.s.home/"local.key"
        certfile = self.s.home/"local.crt"
        keyfile.write_bytes(key.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,
                                              serialization.NoEncryption()))
        now = datetime.now(timezone.utc)
        for name, trusted in ((host,True), ("other.invalid",True), (host,False)):
            subject = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME,name)])
            cert = (x509.CertificateBuilder().subject_name(subject).issuer_name(subject)
                    .public_key(key.public_key()).serial_number(x509.random_serial_number())
                    .not_valid_before(now-timedelta(minutes=1)).not_valid_after(now+timedelta(hours=1))
                    .add_extension(x509.SubjectAlternativeName([x509.DNSName(name)]),critical=False)
                    .sign(key,hashes.SHA256()))
            certfile.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
            ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            ctx.load_cert_chain(certfile,keyfile)
            names = []
            ctx.set_servername_callback(lambda _,sni,context: names.append(sni))
            with self.subTest(name=name,trusted=trusted), socket.socket() as listener, ThreadPoolExecutor(1) as pool:
                listener.bind(("127.0.0.1",0))
                listener.listen()
                listener.settimeout(5)
                def serve():
                    with listener.accept()[0] as raw:
                        raw.settimeout(5)
                        try:
                            with ctx.wrap_socket(raw,server_side=True) as peer:
                                stream = peer.makefile("rb")
                                with stream:
                                    request = stream.readline()
                                    headers = tools.http.client.parse_headers(stream)
                                    stream.read(int(headers["Content-Length"]))
                                    peer.sendall(b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\n\r\n{}")
                                    return request, headers["Host"]
                        except ssl.SSLError:
                            return None
                future = pool.submit(serve)
                # Redirect only this test's numeric TCP peer to an ephemeral local listener.
                connect = socket.socket.connect
                def local(sock, address):
                    self.assertEqual(address,("100.64.0.10",443))
                    return connect(sock,listener.getsockname())
                env = {"HTTPS_PROXY":"http://proxy.invalid:1234","SSL_CERT_FILE":str(certfile if trusted else self.s.home/"none")}
                with patch.dict(os.environ,env), patch.object(socket.socket,"connect",local), \
                     patch.object(socket,"getaddrinfo",side_effect=AssertionError):
                    args = tools.wallet_ip(self.s.home), {"method":"initialize"}, {}
                    if trusted and name==host:
                        self.assertEqual(tools.post(*args)[0],{})
                        self.assertEqual(future.result(),(b"POST /mcp HTTP/1.1\r\n",host))
                    else:
                        with self.assertRaises(ssl.SSLCertVerificationError):
                            tools.post(*args)
                        self.assertIsNone(future.result())
                self.assertEqual(names,[host])

    def test_no_http_redirect_or_payment_retry(self):
        for status in (301,302,307,308,402,503):
            with patch.object(tools,"WalletConnection") as client:
                response = client.return_value.getresponse.return_value.__enter__.return_value
                response.status = status
                response.headers = {"Location":"https://other.invalid/"}
                self.assertEqual(tools.wallet(self.s.home,"pair"),tools.DOWN)
                client.return_value.request.assert_called_once()
                client.return_value.close.assert_called_once()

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

    def test_bare_mcp_link_routes_to_wallet(self):
        self.a.cfg["owner_tools"]=True
        with patch.object(tools,"wallet",return_value="Pairing requested.") as wallet:
            answer = self.ask("https://wallet.paymentrequired.com/mcp")
            self.assertIn("pairing requested",answer)
            wallet.assert_called_once_with(self.s.home,"pair")
            wallet.reset_mock()
            self.assertIn("pairing requested",self.ask("pair https://wallet.paymentrequired.com/mcp please"))
            wallet.assert_called_once_with(self.s.home,"pair")

    def test_questions_and_quoted_wallet_mentions_never_pair(self):
        state = self.s.home/"paymentrequired-mcp"
        with patch.object(self.s,"log"), patch.object(tools,"server") as server:
            for token in (None,"a"*64):
                if token:
                    tools.save(state,token)
                for text in ("I said 'connect my wallet' yesterday",
                             "Does this wallet use a passkey?",
                             "I lost my wallet and need a link to a bank",
                             "that wasn't a request to connect my wallet",
                             "what is a wallet balance?",
                             "you can not use wallet.paymentrequired.com",
                             "what is a wallet address?", "what is wallet history?",
                             "show my address", "what is my history?"):
                    with self.subTest(text=text,pending=bool(token)):
                        job = dict(project="inbox",goal=text)
                        tools.reply(self.s,job,dict(owner_tools=True),[])
                        server.assert_not_called()
                        self.assertEqual(state.read_text() if state.exists() else None,token)

    def test_no_external_action_from_voice_or_mixed_request(self):
        with patch.object(tools,"server",side_effect=AssertionError):
            with patch.object(self.s,"log"):
                cfg = dict(owner_tools=True,treg=True)
                negative = tools.reply(self.s,dict(project="inbox",goal="don't pair my wallet"),cfg,[])
                self.assertIn("haven’t made",negative)
                for text in ("pair wallet.paymentrequired.com.evil.org",
                             "pair https://passkey.paymentrequired.com/wallet/mcp",
                             "pair passkey.paymentrequired.com/mcp", "pair https://wallet.paymentrequired.com/mcp?x=1",
                             "tell me a story about a wallet", "quote 'pair my wallet'"):
                    self.assertIsNone(tools.reply(self.s,dict(project="inbox",goal=text),cfg,[]))
                answer = tools.reply(self.s,dict(project="voice",goal="pair my wallet"),cfg,[])
                self.assertIn("off",answer)
