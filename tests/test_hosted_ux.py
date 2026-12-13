"""A menu lookup never signs in, creates an account or pays for an operation."""
import io
import json
import unittest
from unittest.mock import Mock, patch

from emin.catalog import Catalog, HUB


class HostedDiscovery(unittest.TestCase):
    def setUp(self):
        self.opener = self.enterContext(patch("emin.catalog.urllib.request.build_opener"))
        self.post = self.enterContext(patch("emin.catalog.pay.post", return_value=({"items":[]}, {})))
        self.enterContext(patch("emin.catalog.circle", side_effect=AssertionError("unexpected directory query")))

    def catalog(self, *names):
        rows = [{"name":n, "url":"https://unexpected.example"} for n in names]
        self.opener.return_value.open.return_value = io.BytesIO(json.dumps(rows).encode())
        return Catalog({"hub":"https://hub.example", "circle":True, "memory":"hosted"}, worker=True)

    def test_owner_mail_has_distinct_inputs_and_no_worker_access(self):
        owner = Catalog({"paymentrequired":True})
        worker = Catalog({"paymentrequired":True},worker=True)
        for name, field in [("create_inbox","{}"), ("read_inbox","limit"),
                            ("get_conversation","conversation_id"), ("send_email","Sends now")]:
            op = "mail." + name
            item, = json.loads(owner.discover(op))
            self.assertIn(field, item["usage"])
            self.assertIn("Owner only", worker.discover(op))
        self.assertFalse(worker.offers)
        self.post.assert_not_called()

    def test_exact_service_and_action_avoid_unrelated_paid_offers(self):
        cat = self.catalog(*HUB)
        for query, op in [("Gmail Search", "gmail.search"), ("github review", "github.review"),
                          ("github repos", "github.repos"), ("tasks list", "tasks.list"),
                          ("memory recall", "memory.recall"), ("github create issue", "github.create_issue")]:
            with self.subTest(query=query):
                self.assertEqual(json.loads(cat.discover(query)), [{"id":op, "usage":HUB[op]}])
        self.opener.return_value.open.assert_called_once_with("https://hub.example/tools.json", timeout=20)
        self.post.assert_not_called()

    def test_broad_service_lookups_prioritize_reads(self):
        cat = self.catalog(*HUB)
        for service, first in (("tasks","list"), ("github","repos"), ("gmail","search"), ("memory","wake")):
            rows = json.loads(cat.discover(service))
            self.assertEqual(rows[0]["id"], service+"."+first)
            self.assertLessEqual(len(rows), 3)
            self.assertTrue(all(r["id"].startswith(service+".") for r in rows))
        self.assertNotIn("github.create_issue", cat.offers)
        self.assertNotIn("gmail.send", cat.offers)
        self.post.assert_not_called()

    def test_ambiguous_names_require_an_explicit_choice(self):
        for name, choices in (("connect", ("gmail.connect","github.connect")),
                              ("create", ("agents.create","tasks.create"))):
            cat = self.catalog(*choices)
            hint = cat.discover(name)
            for op in choices:
                self.assertIn(op, hint)
                with self.assertRaisesRegex(ValueError, "Discover"):
                    cat.use(Mock(), {}, "worker", op, {})
            self.assertFalse(cat.offers)
        self.post.assert_not_called()

    def test_disabled_operations_never_fall_through_to_other_services(self):
        cat = self.catalog("github.review", "gmail.connect", "gmail.register", "tasks.list")
        for query in ("github connect", "gmail.register", "gmail search", "github.install",
                      "memory recall", "tasks pause"):
            self.assertIn("Unavailable", cat.discover(query))
        self.assertFalse(cat.offers)
        link = json.loads(cat.discover("gmail connect"))
        self.assertIn("owner", link[0]["usage"])
        self.assertEqual(list(cat.offers), ["gmail.connect"])
        self.post.assert_not_called()

    def test_only_found_read_uses_the_configured_hub(self):
        cat = self.catalog("gmail.read","gmail.search")
        cat.discover("gmail search")
        with self.assertRaisesRegex(ValueError, "Discover"):
            cat.use(Mock(), {}, "worker", "gmail.read", {"id":"example"})
        args = {"query":"travel"}
        self.assertEqual(json.loads(cat.use(Mock(), {}, "worker", "gmail.search", args)), {"items":[]})
        self.post.assert_called_once()
        self.assertEqual(self.post.call_args.args[3:], (
            {"url":"https://hub.example/v1/gmail.search", "x402":True}, args))
