"""Owner stories. Use the real store and signer, with an in-process seller and fake inbox."""
import base64
import importlib.util
import io
import json
import os
import secrets
import tempfile
import unittest
import urllib.error
from datetime import datetime, timedelta
from unittest.mock import patch

from emin import agents, pay, runtime, whatsapp
from emin.catalog import Catalog


def encode(obj):
    return base64.b64encode(json.dumps(obj).encode()).decode()


class ModelChecks(unittest.TestCase):
    def test_exact_lookup_returns_one_contract_and_stays_local(self):
        catalog = Catalog({"paymentrequired":True, "circle":True})
        with patch("emin.catalog.circle") as directory:
            self.assertEqual(json.loads(catalog.discover(" Vault.Get ")),
                             [{"id":"vault.get", "usage":"id: read private record"}])
            self.assertEqual(set(catalog.offers), {"vault.get"})
            self.assertEqual(json.loads(catalog.discover("browser.open"))[0]["usage"],
                             "profile: saved browser name")
            directory.assert_not_called()

    def test_daily_checks_reject_ambiguous_action_and_missing_no_booking_constraint(self):
        from scripts.daily import daily
        def model(messages, schemas):
            self.assertNotIn("memory", [s["function"]["name"] for s in schemas])
            message = {"content":"Who should receive it?"}
            if messages[-1]["content"] == "Send it to her." or messages[-1]["content"].startswith("Such Flüge"):
                fn = {"name":"dispatch", "arguments":json.dumps(
                    {"project":"flight", "brief":"Berlin to Zanzibar Friday 600"})}
                message = {"tool_calls":[{"id":"c1","type":"function","function":fn}]}
            return {"choices":[{"finish_reason":"stop", "message":message}]}
        rows = {x["case"]:x for x in daily(model, memory=False)}
        self.assertEqual(len(rows), 11)
        self.assertTrue(rows["ambiguous"]["unexpected"])
        self.assertFalse(rows["flights"]["passed"])
        self.assertEqual(len(rows["flights"]["missing"]), 1)
        self.assertTrue(all("error" not in x for x in rows.values()))


class Private(unittest.TestCase):
    def test_model_cannot_buy_login_or_session(self):
        with tempfile.TemporaryDirectory() as folder:
            store = runtime.setup(folder)
            a = agents.Agents(store)
            self.addCleanup(a.pool.shutdown)
            a.cfg["tools"] = {
                "portal": {"url":"https://VAULT.paymentrequired.com./vault/get", "type":"http"},
                "session": {"url":"https://browser.paymentrequired.com/mcp"},
            }
            store.submit("trip", "Check a portal")
            job = store.claim("work")
            def call(name, /, **args):
                return {"tool_calls":[{"id":"c", "function":{"name":name, "arguments":json.dumps(args)}}]}
            private = {"record":{"data":{"password":"test-only-password"}}, "capability":"test-only-session"}
            alias = ("https://%76ault.paymentrequired.com/vault/get?ticket=test-only-link", "portal", 1000, "0x"+"ab"*20)
            for steps in (
                [call("find", query="vault.get"), call("use", offer="vault.get", args={"id":"test"})],
                [call("find", query="browser.open"), call("use", offer="browser.open", args={})],
                [call("find", query="portal"), call("use", offer="circle-0", args={})],
                [call("mcp", server="portal", name="post", args={})],
                [call("mcp", server="session", name="open", args={})],
            ):
                seen = []
                replies = iter(steps)
                def model(j, agent, messages, schemas):
                    seen.append(json.dumps(messages))
                    return next(replies, {"content":"done"})
                with self.subTest(step=steps[-1]), patch.object(a, "model", side_effect=model), \
                        patch("emin.catalog.circle", return_value=[alias]), patch("emin.catalog.public"), \
                        patch("emin.pay.post", return_value=(private, {})) as post:
                    with self.assertRaisesRegex(ValueError, "owner|Discover the operation first"):
                        a.worker(job, "research", "Look up the login")
                    post.assert_not_called()
                    self.assertNotIn("test-only-", str(seen) + str(runtime.events(store, 0)))


class Day(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.s = runtime.setup(folder.name)
        whatsapp.init(self.s)
        self.sent = []

    def receive(self, text, mid, sender="user:owner"):
        msg = {"type":"text", "from":sender, "id":mid, "text":{"body":text}}
        whatsapp.ingest(self.s, {"next_offset":1, "entry":[{"changes":[
            {"field":"messages", "value":{"messages":[msg]}}]}]})

    def drain(self):
        for _ in range(20):
            if not whatsapp.deliver(self.s, self.sent.append):
                return
        self.fail("Outbox did not drain")

    def test_bilingual_reminder_deduplicated_after_restart_and_cancel(self):
        note = "/remind 1h 3 Reisepass für morgen einpacken"
        self.receive(note, "a")
        self.receive(note, "a")
        self.receive("/remind cancel 1", "b", "user:someone-else")
        self.drain()
        self.sent.clear()
        self.s = runtime.setup(self.s.home)
        with patch("emin.whatsapp.time.time", return_value=2500000000):
            self.drain()
            self.drain()
        self.assertEqual(len(self.sent), 1)
        self.assertEqual(self.sent[0]["to"], "user:owner")
        self.assertIn("Reisepass", self.sent[0]["text"]["body"])
        self.receive("/remind cancel 1", "c")
        self.drain()
        self.sent.clear()
        with patch("emin.whatsapp.time.time", return_value=2500009999):
            self.drain()
        self.assertEqual(self.sent, [])
        self.assertFalse(self.s.rows("SELECT id FROM jobs"))

    def test_two_projects_steer_and_reject_stale_report(self):
        self.receive("/work visa Monitor the existing application.", "v")
        self.receive("/work flights Compare Friday flights.", "f")
        visa, flight = self.s.claim("work"), self.s.claim("work")
        self.receive("/steer 2 Saturday only. Do not book.", "correction")
        self.s.finish(flight, "STALE Friday offer")
        updated = self.s.claim("work")
        self.assertIn("Saturday only", updated["goal"])
        self.receive("/stop 2", "cancel")
        self.s.finish(updated, "STALE Saturday offer")
        self.s.finish(visa, "Still pending.")
        self.drain()
        self.assertFalse(any("STALE" in str(x) for x in self.sent))
        self.assertEqual(sum("Still pending." in str(x) for x in self.sent), 1)
        self.assertIsNone(self.s.claim("work"))

    def test_free_router_outage_keeps_drafts_private_and_recovers(self):
        a = agents.Agents(self.s)
        a.cfg["local_fallback"] = True
        def route(store, job, agent, spec, body, **kwargs):
            self.assertFalse(spec.get("x402") or spec.get("key_env"))
            if body["model"] == "free" and job["id"] == 1:
                raise urllib.error.HTTPError(spec["url"], 503, "offline", {}, None)
            if agent == "local":
                self.assertTrue(spec["loopback"])
                self.assertNotIn("tools", body)
                self.assertEqual(len(body["messages"]), 1)
            return ({"choices":[{"message":{"content":"Hallo"}, "finish_reason":"stop"}]}, {})
        with a.pool, patch("emin.pay.post", side_effect=route) as calls, patch(
                "emin.diagnostics.models", return_value=["local-test"]):
            self.receive("Bist du da?", "a")
            a.run(self.s.claim("chat"))
            a.run(self.s.claim("local"))
            self.receive("Hallo noch einmal", "b")
            a.run(self.s.claim("chat"))
            self.assertEqual([c.args[4]["model"] for c in calls.call_args_list], ["free","local-test","free"])
        self.assertFalse(self.s.rows("SELECT id FROM charges"))
        self.assertFalse(self.s.rows("SELECT id FROM jobs WHERE kind='work' OR state!='done'"))


@unittest.skipUnless(importlib.util.find_spec("eth_account"), "install the optional signer")
class Purchases(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.s = runtime.setup(folder.name)
        from eth_account import Account
        # The simulated merchant below verifies an ephemeral test EOA.
        key = Account.create()
        self.account = self.enterContext(patch.object(pay, "wallet")).return_value
        self.account.address = key.address
        self.account.authorize.side_effect = lambda auth: "0x"+key.sign_typed_data(**pay.typed(auth)).signature.hex()
        self.enterContext(patch.object(pay, "wallet_status", return_value="configured"))
        self.s.set_cap("cea", 12000)
        self.nonces = set()
        self.history = []
        self.password = secrets.token_hex(16)
        self.results = {
            "https://auto.paymentrequired.com/v1/chat/completions":
                {"choices":[{"message":{"content":"Check the existing application only."}, "finish_reason":"stop"}]},
            "https://vault.paymentrequired.com/vault/get":
                {"ok":True, "type":"login", "record":{"v":1, "type":"login", "data":{"password":self.password}}},
            "https://browser.paymentrequired.com/v1/browser/open":
                {"profile_id":"trip", "capability":secrets.token_hex(16)},
        }
        self.drop = False
        # No outgoing socket. Exercise quote selection, signing, validation and journaling.
        self.enterContext(patch("urllib.request.build_opener", return_value=self))
        self.enterContext(patch("emin.pay.balance", return_value=12000))

    def open(self, request, timeout):
        from eth_account import Account
        from eth_account.messages import encode_typed_data
        url = request.full_url
        self.assertIn(url, self.results)
        price = "10000" if url.endswith("/open") else "1000"
        quote = dict(network=pay.NETWORK, scheme="exact", asset=pay.USDC, amount=price,
                     payTo="0x"+"ab"*20, maxTimeoutSeconds=60)
        signature = request.get_header("Payment-signature")
        if not signature:
            challenge = dict(x402Version=2, resource={"url":url}, accepts=[quote])
            raise urllib.error.HTTPError(url, 402, "quote", {"Payment-Required":encode(challenge)}, None)
        payload = pay.decode(signature)["payload"]
        auth = payload["authorization"]
        owner = Account.recover_message(encode_typed_data(**pay.typed(auth)), signature=payload["signature"])
        self.assertEqual((owner, auth["from"], auth["value"], auth["to"]),
                         (self.account.address, self.account.address, price, quote["payTo"]))
        self.assertNotIn(auth["nonce"], self.nonces)
        self.nonces.add(auth["nonce"])
        self.history.append(url)
        if self.drop:
            raise TimeoutError("lost after signing")
        receipt = dict(success=True, network=pay.NETWORK, transaction="0x"+secrets.token_hex(32), payer=owner)
        response = io.BytesIO(json.dumps(self.results[url]).encode())
        response.headers = {"Payment-Response":encode(receipt)}
        return response

    def buy(self, job, op, **args):
        catalog = Catalog({"paymentrequired":True})
        self.assertEqual(json.loads(catalog.discover(op))[0]["id"], op)
        # The test driver acts as the owner, outside the model loop.
        return json.loads(catalog.use(self.s, job, "cli", op, args, owner=True))

    def test_same_payer_for_plan_and_login_then_budget_exhausted(self):
        self.s.submit("trip", "Check application")
        job = self.s.claim("work")
        a = agents.Agents(self.s)
        with a.pool:
            plan = a.model(job, "pma-trip", [{"role":"user","content":job["goal"]}], [])
        self.assertIn("existing application", plan["content"])
        self.assertEqual(self.buy(job, "vault.get", id="portal")["record"]["data"]["password"], self.password)
        self.assertEqual(self.buy(job, "browser.open", profile="trip")["profile_id"], "trip")
        with self.assertRaisesRegex(ValueError, "budget"):
            self.buy(job, "browser.open", profile="other")
        self.assertEqual(len(self.history), 3)
        self.assertEqual(self.s.rows("SELECT scope,sum(amount) total,count(distinct receipt) n FROM charges "
                                     "WHERE state='paid' GROUP BY scope"), [{"scope":"cea","total":12000,"n":3}])
        self.assertNotIn(self.password, str(runtime.events(self.s, 0)))

    def test_lost_browser_receipt_blocks_resume_after_restart(self):
        self.s.submit("trip", "Open the visa portal")
        job = self.s.claim("work")
        self.drop = True
        with self.assertRaisesRegex(RuntimeError, "Check payment"):
            self.buy(job, "browser.open", profile="trip")
        after = runtime.setup(self.s.home)
        after.recover()
        self.assertEqual(after.control(job["id"], "resume"), "paused")
        self.assertIsNone(after.claim("work"))
        self.assertEqual(after.rows("SELECT state FROM charges"), [{"state":"held"}])
        self.assertEqual(len(self.history), 1)

    @unittest.skipUnless(os.getenv("EMIN_TEST_CHROMIUM"), "optional browser rehearsal")
    def test_visa_read_only_with_owner_step_and_daily_checks(self):
        """The test drives the portal and connects calendar events to the owner job."""
        from playwright.sync_api import sync_playwright

        whatsapp.init(self.s)
        owner = {"type":"text","from":"user:owner","id":"visa",
                 "text":{"body":"/work visa Save draft, wait for me, then check daily. Never submit."}}
        whatsapp.ingest(self.s, {"next_offset":1, "entry":[{"changes":[
            {"field":"messages", "value":{"messages":[owner]}}]}]})
        job = self.s.claim("work")
        profile = self.buy(job, "browser.open", profile="trip")
        login = self.buy(job, "vault.get", id="portal")["record"]["data"]
        session = self.s.home / profile["profile_id"]
        status = "Draft"
        url = "https://portal.invalid/"
        # A fake site isolated by interception. Neither login nor submit can hit the network.
        def site(route):
            if route.request.url != url:
                return route.abort()
            route.fulfill(content_type="text/html", body="""
                <input type=password><button id=login>Sign in</button>
                <input id=draft><button id=save>Save</button>
                <button id=submit>Submit</button><output></output>
                <script>
                function render(){
                  if(!localStorage.signed)return;
                  draft.value=localStorage.ref||'';
                  document.querySelector('output').textContent=""" + json.dumps(status) + """;
                }
                login.onclick=()=>{if(document.querySelector('input').value===window.fixture){
                  localStorage.signed='yes';render()}};
                save.onclick=()=>{if(localStorage.signed)localStorage.ref=draft.value};
                submit.onclick=()=>localStorage.submitted='yes';
                render()
                </script>""")

        with sync_playwright() as pw:
            chromium = pw.chromium.launch(executable_path=os.environ["EMIN_TEST_CHROMIUM"])
            ctx = chromium.new_context()
            ctx.route("**/*", site)
            page = ctx.new_page()
            page.goto(url)
            page.evaluate("(s)=>window.fixture=s", self.password)
            page.locator("input[type=password]").fill(login["password"])
            page.click("#login")
            self.assertEqual(page.locator("output").inner_text(), "Draft")
            page.fill("#draft", "TRIP-123")
            page.click("#save")
            ctx.storage_state(path=session)
            ctx.close()
            self.s.control(job["id"], "pause")
            self.assertIsNone(self.s.claim("work"))
            # Simulated owner confirms the draft outside the agent.
            runtime.command(self.s, f"/resume {job['id']}")
            watch = self.s.claim("work")
            schedule = self.s.home / "calendar" / "visa.md"
            schedule.write_text("---\nwhen: every 1d\nproject: visa\n---\nRead TRIP-123 only")
            start = datetime.fromtimestamp(schedule.stat().st_mtime)
            for day, status in enumerate(("Pending", "Approved"), start=1):
                self.s = runtime.setup(self.s.home)
                now = start + timedelta(days=day, minutes=day)
                self.s.tick(now)
                self.s.tick(now)
                check = self.s.claim("work")
                self.assertIn("TRIP-123", check["goal"])
                self.assertIsNone(self.s.claim("work"))
                ctx = chromium.new_context(storage_state=session)
                ctx.route("**/*", site)
                page = ctx.new_page()
                page.goto(url)
                self.assertEqual(page.input_value("#draft"), "TRIP-123")
                self.assertIsNone(page.evaluate("localStorage.getItem('submitted')"))
                observed = page.locator("output").inner_text()
                self.assertEqual(observed, status)
                self.s.finish(check, observed)
                ctx.close()
                if observed == "Approved":
                    schedule.unlink()
                    self.s.finish(watch, "Your visa is approved.")
            chromium.close()
        self.s = runtime.setup(self.s.home)
        self.s.tick(start + timedelta(days=5))
        self.assertIsNone(self.s.claim("work"))
        messages = []
        for _ in range(10):
            whatsapp.deliver(self.s, messages.append)
        self.assertEqual(sum("Your visa is approved." in str(m) for m in messages), 1)
        self.assertEqual(len(self.history), 2)
        for secret in (self.password, profile["capability"]):
            self.assertNotIn(secret, str(messages) + str(runtime.events(self.s, 0)))
