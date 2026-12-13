import base64
import io
import json
import unittest
import urllib.error
from email.message import Message
from unittest.mock import patch

from emin import pay
from emin.auto_quote import URL, auto_quote


def challenge(amount="1000", url=URL, network=pay.NETWORK):
    data = {"x402Version": 2, "resource": {"url": url}, "accepts": [{
        "scheme": "exact", "network": network, "asset": pay.USDC, "amount": amount,
        "payTo": "0x" + "fa" * 20, "maxTimeoutSeconds": 60,
    }]}
    return base64.b64encode(json.dumps(data).encode()).decode()


def reject(*values, code=402):
    headers = Message()
    for value in values:
        headers["Payment-Required"] = value
    return urllib.error.HTTPError(URL, code, "upstream detail", headers, io.BytesIO(b"private"))


class AutoQuoteTests(unittest.TestCase):
    def call(self, failure=None):
        with patch("urllib.request.build_opener") as opener, \
             patch.object(pay, "wallet", side_effect=AssertionError), \
             patch.object(pay, "sign", side_effect=AssertionError), \
             patch.object(pay, "post", side_effect=AssertionError):
            transport = opener.return_value.open
            transport.side_effect = failure
            result = auto_quote()
            opener.assert_called_once_with(pay.Direct)
            transport.assert_called_once()
            request, = transport.call_args.args
            self.assertEqual(request.full_url, "https://auto.paymentrequired.com/v1/chat/completions")
            self.assertEqual(request.get_method(), "POST")
            self.assertEqual(request.headers, {"Content-type": "application/json"})
            self.assertEqual(json.loads(request.data), {
                "model": "auto", "messages": [{"role": "user", "content": "hello"}], "stream": False})
            self.assertIn("No payment sent", result)
            self.assertNotIn("private", result)
            return result

    def test_valid_price_is_exact(self):
        self.assertEqual(self.call(reject(challenge())),
                         "Auto Router quoted 0.001 USDC on Base. No payment sent.")
        self.assertIn("0.000001 USDC", self.call(reject(challenge("1"))))
        self.assertIn("123456789123.456789 USDC", self.call(reject(challenge("123456789123456789"))))

    def test_invalid_quote_is_not_a_price(self):
        for failure in (reject(), reject("bad"), reject(challenge(), challenge()),
                        reject(challenge(url="https://elsewhere.invalid/")),
                        reject(challenge(network="eip155:1")), reject(challenge("0"))):
            with self.subTest(error=failure):
                self.assertIn("no valid", self.call(failure))

    def test_response_errors_do_not_retry_or_switch_to_free(self):
        self.assertIn("without a price", self.call())
        for code in (302, 429, 503):
            self.assertIn(f"HTTP {code}", self.call(reject(code=code)))
        self.assertIn("Could not reach", self.call(TimeoutError("private")))
