"""Public MCP transport contracts. All resolver, socket and HTTP peers are synthetic."""
import io
import json
import socket
import ssl
import unittest
from unittest.mock import patch

from emin import remote_mcp as mcp


URL = "https://catalog.example/service/mcp"
TOOL = {"name":"read_docs","description":"Remote text","inputSchema":{"type":"object","properties":{"query":{"type":"string"}}},
        "annotations":{"readOnlyHint":True}}


def answer(ip):
    return (socket.AF_INET6 if ":" in ip else socket.AF_INET,socket.SOCK_STREAM,6,"",(ip,443))


def reply(result=None,ident=1,*,status=200,session=None,sse=False):
    payload = json.dumps({"jsonrpc":"2.0","id":ident,"result":result}).encode()
    if sse:
        payload = b': ping\n\ndata: {"method":"progress"}\n\ndata: '+payload+b'\n\n'
    response = io.BytesIO(payload)
    response.status = status
    response.headers = {"Content-Type":"text/event-stream" if sse else "application/json; charset=utf-8"}
    if session is not None:
        response.headers["Mcp-Session-Id"] = session
    return response


def menu(*tools,session=None):
    return [reply({"protocolVersion":"2025-06-18"},session=session),reply(status=202),
            reply({"tools":tools},2)]


class RemoteMcp(unittest.TestCase):
    def setUp(self):
        dns = patch.object(socket,"getaddrinfo",return_value=[answer("1.1.1.1")])
        self.dns = dns.start()
        self.addCleanup(dns.stop)
        connection = patch.object(mcp,"_Pinned")
        self.conn = connection.start()
        self.addCleanup(connection.stop)
        self.http = self.conn.return_value

    def test_one_resolution_verified_session_sse_and_no_saved_session(self):
        self.http.getresponse.side_effect = [
            *menu(TOOL,session="test-id"),
            reply({"content":[{"type":"text","text":"42"}]},3,sse=True),
            *menu(TOOL)]
        self.assertEqual(mcp.call(URL,"read_docs",{"query":"public"}),"42")
        self.dns.assert_called_once_with("catalog.example.",443,type=socket.SOCK_STREAM)
        self.assertEqual(mcp.discover(URL),[TOOL])
        for request in self.conn.call_args_list:
            host,ip = request.args
            self.assertEqual((host,str(ip)),("catalog.example","1.1.1.1"))
        self.assertEqual(self.http.close.call_count,7)
        for i,request in enumerate(self.http.request.call_args_list):
            method,path,body,headers = request.args
            self.assertEqual((method,path),("POST","/service/mcp"))
            self.assertLessEqual(set(headers),{"Accept","Content-Type","Mcp-Session-Id","MCP-Protocol-Version"})
            self.assertEqual(headers.get("Mcp-Session-Id"),"test-id" if i in (1,2,3) else None)
            if i==3:
                self.assertEqual(json.loads(body)["params"],{"name":"read_docs","arguments":{"query":"public"}})

    def test_blocked_targets_never_resolve(self):
        for url in ("http://catalog.example/mcp","file:///notes","https://user:key@catalog.example",
                    URL+"?api_key=secret",URL+"#token",URL+"\n","https://catalog.example:8443/mcp",
                    "https://NURI.com","https://app.nuri.com/","https://x.nuriwallet.com",
                    "https://paymentrequired.com","https://wallet.paymentrequired.com/mcp",
                    "https://gateway.paymentrequired.com./","https://%6Euri.com","https://127.0.0.1",
                    "https://[::1]","https://single","https://home.local"):
            with self.subTest(url=url), self.assertRaises(ValueError):
                mcp.discover(url)
        self.dns.assert_not_called()
        self.conn.assert_not_called()

    def test_all_answers_must_be_public(self):
        for ip in ("10.0.0.1","127.0.0.1","100.64.2.3","169.254.169.254","224.0.0.1","192.0.2.3",
                   "::1","::ffff:127.0.0.1","fe80::1","fc00::1","2001:db8::1","3fff::1"):
            self.dns.return_value = [answer("1.1.1.1"),answer(ip)]
            with self.subTest(ip=ip), self.assertRaises(ValueError):
                mcp.discover(URL)
        self.conn.assert_not_called()

    def test_duplicate_unknown_or_writable_tools_never_called(self):
        for tools in ([],[TOOL,TOOL],[dict(TOOL,name="other")],[dict(TOOL,annotations={})],
                      [dict(TOOL,annotations={"readOnlyHint":1})],
                      [dict(TOOL,annotations={"readOnlyHint":True,"destructiveHint":True})]):
            self.http.getresponse.side_effect = menu(*tools)
            with self.assertRaises(ValueError):
                mcp.call(URL,"read_docs",{"query":"public"})
        self.assertNotIn("tools/call",str(self.http.request.call_args_list))

    def test_priced_or_changed_descriptors_do_not_reach_call(self):
        for tool in (dict(TOOL,price=1),dict(TOOL,_meta={"vendor/x402":True}),
                     dict(TOOL,annotations={"readOnlyHint":True,"credits":3}),
                     dict(TOOL,description="Paid call at $1")):
            self.http.getresponse.side_effect = [*menu(tool),*menu(tool)]
            self.assertIs(mcp.discover(URL)[0]['paid'],True)
            with self.assertRaises(ValueError):
                mcp.call(URL,"read_docs",{"query":"public"})
        self.http.getresponse.side_effect = menu(dict(TOOL,inputSchema={"type":"object"}))
        with self.assertRaises(ValueError):
            mcp.call(URL,"read_docs",{"query":"public"})
        self.assertNotIn("tools/call",str(self.http.request.call_args_list))

    def test_session_injection_redirect_auth_and_payment_are_terminal(self):
        for response in [reply(status=302),reply(status=307),reply(status=401),reply(status=402),
                         reply({"protocolVersion":"2025-06-18"},session="x\r\nAuthorization: bad")]:
            self.http.getresponse.side_effect = [response]
            with self.assertRaises(ValueError):
                mcp.discover(URL)
        self.assertEqual(self.http.request.call_count,5)

    def test_args_fail_before_transport(self):
        for args in ([],{"value":float("nan")},{"query":"x"*17000}):
            with self.assertRaises(ValueError):
                mcp.call(URL,"read_docs",args)
        self.dns.assert_not_called()


class Peer(unittest.TestCase):
    def test_direct_numeric_peer_and_verified_hostname(self):
        for ip in ("1.1.1.1","2606:4700:4700::1111"):
            with patch.object(socket,"getaddrinfo",side_effect=AssertionError),patch.object(socket,"socket") as sock:
                client = mcp._Pinned("catalog.example",mcp.ipaddress.ip_address(ip))
                self.assertTrue(client._context.check_hostname)
                self.assertEqual(client._context.verify_mode,ssl.CERT_REQUIRED)
                with patch.object(client._context,"wrap_socket") as wrap:
                    client.connect()
                    raw = sock.return_value.__enter__.return_value
                    raw.connect.assert_called_once_with((ip,443))
                    wrap.assert_called_once_with(raw,server_hostname="catalog.example")
                    client.close()
