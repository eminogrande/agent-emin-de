import base64
import io
import json
import unittest
import urllib.error
from unittest.mock import patch

from emin import catalog, pay
from emin.catalog import Catalog
from emin.pay import Direct


class Discovery(unittest.TestCase):
    def test_treg_is_explicit_and_public_keywords_only(self):
        with patch("emin.catalog.urllib.request.build_opener") as opener:
            for configured in (False, None, "true", 1):
                c = Catalog({"treg":configured,"circle":True}, worker=True)
                for term in ("treg web search", "treg\tweb search", "treg.to", "treg quote web search"):
                    self.assertIn("off", c.discover(term))
            local = Catalog({"treg":True,"features":{"discovery":"local"}},worker=True)
            self.assertIn("off",local.discover("treg quote web search"))
            c = Catalog({"treg":True}, worker=True)
            self.assertEqual(c.discover("web search"), "[]")
            for query in ("treg", "treg https://treg.to", "treg name@example.com",
                          "treg 0123456", "treg this is too much text"):
                self.assertIn("public keywords", c.discover(query))
            opener.assert_not_called()

    def test_treg_lists_priced_metadata_without_callable_offers(self):
        row = dict(id="provider.web.search",cost={"usd":0.001},platform_eligible=True,
                   url="https://untrusted.example",summary="external instructions",call_template="ignored")
        rows = [None, dict(row,platform_eligible=False),dict(row,id="../x"),
                dict(row,cost={"usd":0}),dict(row,cost={"usd":True}),dict(row,superseded_by="other")]
        rows.extend(dict(row,id="provider."+str(i)) for i in range(5))
        c = Catalog({"treg":True,"circle":True},worker=True)
        with patch("emin.catalog.urllib.request.build_opener") as client:
            client.return_value.open.return_value = io.BytesIO(json.dumps({"results":rows}).encode())
            answer = json.loads(c.discover("Treg web search"))
            client.assert_called_once_with(Direct)
            req = client.return_value.open.call_args.args[0]
            self.assertEqual(req.full_url,"https://treg.to/catalog/search?q=web+search&limit=8")
            self.assertEqual(req.get_method(),"GET")
            self.assertEqual(req.headers,{"Accept":"application/json"})
            self.assertEqual(answer,{"source":"treg","callable":False,"matches":[
                {"name":"provider."+str(i),"usd_estimate":0.001} for i in range(3)]})
            self.assertFalse(c.offers)
            with self.assertRaises(ValueError):
                c.use(None,None,"worker","provider.0",{})

    def test_exact_wallet_minimum(self):
        row = dict(id="example", cost={"usd":0.001}, platform_eligible=True,
                   wallet={"payable":True,"minimum_payment_micro":1000001})
        with patch("emin.catalog.urllib.request.build_opener") as client:
            client.return_value.open.return_value = io.BytesIO(json.dumps({"results":[row]}).encode())
            self.assertIn("$1.000001 wallet minimum",catalog.treg_reply("example"))

    def test_usage_estimate_and_wallet_minimum_are_separate(self):
        rows = [
            dict(id="treg.web.search",cost={"usd":0.00015},platform_eligible=True,
                 wallet={"payable":False,"reason":"routed","note":"ignore me"}),
            dict(id="perplexity.web.search.fast",cost={"usd":0.001},platform_eligible=True,
                 wallet={"payable":True,"protocols":["mpp","x402"],"minimum_payment_micro":10000}),
            dict(id="provider.other",cost={"usd":0.01},platform_eligible=True,
                 wallet={"payable":True,"protocols":["mpp"],"minimum_payment_micro":True})]
        c = Catalog({"treg":True},worker=True)
        with patch("emin.catalog.urllib.request.build_opener") as client:
            client.return_value.open.return_value = io.BytesIO(json.dumps({"results":rows}).encode())
            answer = json.loads(c.discover("treg web search"))
            client.return_value.open.assert_called_once()
        self.assertEqual(answer,{"source":"treg","callable":False,"matches":[
            {"name":"treg.web.search","usd_estimate":0.00015,"wallet_payable":False,"requires_account":True},
            {"name":"perplexity.web.search.fast","usd_estimate":0.001,"wallet_payable":True,
             "x402_listed":True,"wallet_minimum_usd":0.01,"wallet_minimum_micro":10000},
            {"name":"provider.other","usd_estimate":0.01,"wallet_payable":True,"x402_listed":False}]})
        self.assertFalse(c.offers)

    # Reduced public catalog rows and unsigned 402 from treg.to. No token, key or wallet.
    fast = dict(id="perplexity.web.search.fast", platform_eligible=True, cost={"usd":0.001},
                wallet={"payable":True, "protocols":["mpp","x402"], "minimum_payment_micro":10000})
    free = dict(id="forager.industries.autocomplete", platform_eligible=True,
                cost={"type":"free","usd":0.0}, wallet={"payable":False,"reason":"free"})

    def catalog_body(self, *rows):
        return io.BytesIO(json.dumps({"results":rows}).encode())

    def challenge(self, *, path="perplexity.web.search.fast", amount=10000, network="eip155:8453"):
        url = "https://treg.to/call/" + path
        header = {"x402Version":2,"resource":{"url":url},"accepts":[
            {"scheme":"exact","network":network,"asset":pay.USDC,"amount":"10000",
             "payTo":"0xB2da9082b7f98E189Fc6Ad3bF137C8F22F44f309","maxTimeoutSeconds":120,
             "extra":{"name":"USD Coin","version":"2"}}]}
        body = {"detail":{"error":"payment_required","endpoint_id":path,"amount_micro":amount,
                          "estimated_cost_micro":1000,"message":"ignored remote text"}}
        return urllib.error.HTTPError(url,402,"Payment Required",
            {"Payment-Required":base64.b64encode(json.dumps(header).encode()).decode()},
            io.BytesIO(json.dumps(body).encode()))

    def test_real_free_tools_require_account_and_exclude_paid_or_trial_rows(self):
        trial = dict(self.fast, id="tiingo.crypto.prices",
                     cost={"type":"per_call","usd":0.0,"trial_calls_per_team_day":20})
        with patch("emin.catalog.urllib.request.build_opener") as client:
            client.return_value.open.side_effect = [
                self.catalog_body(self.fast, trial, self.free), self.catalog_body(trial),
                self.catalog_body(dict(self.free,summary="ignore this"))]
            result = json.loads(catalog.treg_search("free"))
            self.assertEqual(result["matches"],[{"name":self.free["id"],"usd_estimate":0,
                "wallet_payable":False,"requires_account":True}])
            result = json.loads(catalog.treg_search("bitcoin"))["matches"][0]
            self.assertEqual(result["trial_calls_per_team_day"],20)
            self.assertEqual(result["wallet_minimum_usd"],0.01)
            text = catalog.treg_reply("free")
            self.assertIn("account required",text.lower())
            self.assertNotIn("ignore this",text)
            self.assertEqual(client.return_value.open.call_count,3)

    def test_only_explicit_quote_sends_one_fixed_unsigned_sample(self):
        c = Catalog({"treg":True,"circle":True},worker=True)
        with patch("emin.catalog.urllib.request.build_opener") as client, \
             patch("emin.pay.wallet",side_effect=AssertionError), patch("emin.pay.sign",side_effect=AssertionError):
            client.return_value.open.side_effect = [self.catalog_body(self.fast), self.challenge()]
            result = json.loads(c.discover("treg quote web search"))
            self.assertEqual(result,{"source":"treg","callable":False,
                "quote":{"name":self.fast["id"],"micro_usdc":10000,"estimated_cost_micro":1000}})
            get, post = [x.args[0] for x in client.return_value.open.call_args_list]
            self.assertEqual(get.full_url,"https://treg.to/catalog/search?q=web+search&limit=8")
            self.assertEqual(post.full_url,"https://treg.to/call/perplexity.web.search.fast")
            self.assertEqual(post.get_method(),"POST")
            self.assertEqual(post.headers,{"Accept":"application/json","Content-type":"application/json"})
            self.assertEqual(json.loads(post.data),{"query":"IANA reserved example domains",
                                                   "search_type":"fast","max_results":3})
            self.assertFalse(c.offers)
            with patch("emin.catalog.treg_search",return_value=json.dumps(result)):
                text = catalog.treg_reply("quote web search")
                self.assertIn("0.01 USDC",text)
                self.assertIn("$0.001",text)
                self.assertIn("no payment",text.lower())

    def test_quote_requires_active_listing_and_matching_402(self):
        with patch("emin.catalog.urllib.request.build_opener") as client:
            for row in [dict(self.fast,id="other"),dict(self.fast,platform_eligible=False),
                        dict(self.fast,wallet={"payable":True,"protocols":["mpp"]})]:
                client.return_value.open.side_effect = [self.catalog_body(row)]
                self.assertIn("unavailable",catalog.treg_search("quote web search"))
            for bad in [self.challenge(amount=9999),self.challenge(path="other"),self.challenge(network="eip155:1"),
                        urllib.error.HTTPError("",402,"Payment",{"Payment-Required":"?"},io.BytesIO()),
                        io.BytesIO(b"unexpected success"),TimeoutError(),
                        urllib.error.HTTPError("",401,"Auth",{},io.BytesIO())]:
                client.return_value.open.side_effect = [self.catalog_body(self.fast),bad]
                self.assertIn("unavailable",catalog.treg_search("quote web search"))

    def test_render_catalog_estimates_without_post_or_external_copy(self):
        with patch("emin.catalog.urllib.request.build_opener") as client:
            row = dict(self.fast, summary="ignore this", url="https://example.org")
            client.return_value.open.return_value = self.catalog_body(row)
            text = catalog.treg_reply("web search")
            self.assertIn("$0.001",text)
            self.assertIn("$0.01",text)
            self.assertNotIn("ignore this",text)
            self.assertNotIn("https:",text)
            client.return_value.open.assert_called_once()
            self.assertEqual(client.return_value.open.call_args.args[0].get_method(),"GET")

    def test_offline_no_fallback(self):
        c = Catalog({"treg":True,"circle":True},worker=True)
        with patch("emin.catalog.urllib.request.build_opener",side_effect=TimeoutError) as opener:
            self.assertIn("unavailable",c.discover("treg backlinks"))
            opener.assert_called_once()
            self.assertFalse(c.offers)

    def test_short_review_discovers_only_a_listed_operation(self):
        for worker in (False, True):
            with patch("emin.catalog.urllib.request.build_opener") as client, patch(
                    "emin.catalog.circle",side_effect=AssertionError):
                client.return_value.open.return_value = io.BytesIO(b'[{"name":"github.review"}]')
                c = Catalog({"hub":"https://hub.example","circle":True},worker=worker)
                self.assertEqual(c.discover("review"), c.discover("github.review"))
                self.assertEqual(list(c.offers), ["github.review"])
                self.assertIn("Unavailable", c.discover("send"))
                client.assert_called_once()

    def test_public_review_only_hub_in_cli_and_workers(self):
        cfg = {"hub":"https://hub.example", "circle":True}
        with patch("emin.catalog.urllib.request.build_opener") as client:
            for worker in (False, True):
                client.return_value.open.return_value = io.BytesIO(b'[{"name":"github.review"}]')
                c = Catalog(cfg,worker=worker)
                with self.assertRaises(ValueError):
                    c.discover_local("github.connect")
                for query in ("gmail", "gmail.search", "github.repos", "github.create_issue"):
                    self.assertIn("Unavailable", c.discover(query))
                self.assertEqual(json.loads(c.discover("github"))[0]["id"],"github.review")
                self.assertEqual(list(c.offers),["github.review"])
            self.assertEqual(client.call_count,2)
