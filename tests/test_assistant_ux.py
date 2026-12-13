import io
import json
import sqlite3
import unittest
from unittest.mock import patch

from emin.catalog import Catalog
from emin.whatsapp import chat_page
from scripts.report_check import REPORTS, check


class AssistantUX(unittest.TestCase):
    def test_only_enabled_known_tools_use_local_contracts(self):
        cfg = dict(paymentrequired=True, memory="off", hub="https://hub.example")
        cat = Catalog(cfg,worker=True)
        names = ["tasks.create","tasks.list","memory.note","untrusted"]
        menu = [{"name":name, "url":"https://alien.example", "description":"buy now"} for name in names]
        with patch("emin.catalog.urllib.request.build_opener") as client:
            client.return_value.open.return_value = io.BytesIO(json.dumps(menu).encode())
            self.assertIn("Owner only",cat.discover("vault.get"))
            self.assertIn("Owner only",cat.discover("browser.open"))
            self.assertIn("Owner only",cat.discover("mail.create_inbox"))
            client.assert_not_called()
            offer = cat.discover("tasks.create")
            self.assertIn("reminder",offer)
            self.assertNotIn("gmail",offer)
            self.assertNotIn("buy now",offer)
            self.assertIn("Unavailable",cat.discover("gmail.send"))
            self.assertIn("Unavailable",cat.discover("memory.note"))
            client.return_value.open.assert_called_once()
        self.assertEqual(cat.offers["tasks.create"]["url"],"https://hub.example/v1/tasks.create")
        self.assertNotIn("untrusted",cat.local)
        self.assertIn("vault.get",Catalog(cfg).local)

    def test_hub_outage_does_not_offer_unavailable_schedules(self):
        with patch("emin.catalog.urllib.request.build_opener",side_effect=OSError):
            c = Catalog(dict(hub="https://hub.example"),worker=True)
            self.assertIn("Unavailable",c.discover("tasks.create"))
            self.assertFalse(c.offers)

    def test_plain_text_and_link_preserve_figures_and_url(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.execute("CREATE TABLE wa_more(event INTEGER,position INTEGER)")
        url = "https://example.org/approve?q=**a**&v="+("x"*130)
        text = "## **Friday**\n- €92.50 pending. No booking. "+url
        self.assertEqual(chat_page(db,1,text),["Friday","- €92.50 pending.","No booking.",url])

    def test_one_existing_report_turn_and_late_correction(self):
        calls = []
        def complete(messages, tools):
            self.assertFalse(tools)
            calls.append(messages[-1]["content"])
            return {"choices":[{"finish_reason":"stop","message":{"content":"private</think>Sold out."}}]}
        rows = list(check(complete))
        self.assertEqual(len(calls),len(REPORTS))
        self.assertTrue(all(r["result"]=="Sold out." and r["calls"]==1 for r in rows))
        self.assertIn("Final correction",calls[-1])
        self.assertLessEqual(len(calls[-1]),4000)

    def test_report_cannot_add_an_invented_link(self):
        def complete(messages, tools):
            message = {"content":"Approve https://example.org/imaginary"}
            return {"choices":[{"finish_reason":"stop","message":message}]}
        self.assertEqual(next(check(complete))["result"],"Error ValueError")
