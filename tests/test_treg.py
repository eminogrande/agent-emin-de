import io
import json
import unittest
from unittest.mock import patch

from emin.catalog import Catalog
from emin.pay import Direct


class Discovery(unittest.TestCase):
    def test_treg_is_explicit_and_public_keywords_only(self):
        with patch("emin.catalog.urllib.request.build_opener") as opener:
            for configured in (False, None, "true", 1):
                c = Catalog({"treg":configured,"circle":True}, worker=True)
                for term in ("treg web search", "treg\tweb search", "treg.to"):
                    self.assertIn("off", c.discover(term))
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
            {"name":"treg.web.search","usd_estimate":0.00015,"wallet_payable":False},
            {"name":"perplexity.web.search.fast","usd_estimate":0.001,"wallet_payable":True,
             "x402_listed":True,"wallet_minimum_usd":0.01},
            {"name":"provider.other","usd_estimate":0.01,"wallet_payable":True,"x402_listed":False}]})
        self.assertFalse(c.offers)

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
