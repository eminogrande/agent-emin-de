"""One anonymous Auto Router price check. No wallet, chat history or model fallback."""
import http.client
import json
import urllib.error
import urllib.request
from decimal import Decimal

from . import pay

URL = "https://auto.paymentrequired.com/v1/chat/completions"


def auto_quote():
    body = {"model": "auto", "messages": [{"role": "user", "content": "hello"}], "stream": False}
    request = urllib.request.Request(URL, json.dumps(body).encode(), {"Content-Type": "application/json"})
    try:
        with urllib.request.build_opener(pay.Direct).open(request, timeout=6):
            return "Auto Router replied without a price quote. No payment sent."
    except urllib.error.HTTPError as error:
        with error:
            if error.code != 402:
                return f"Auto Router price unavailable (HTTP {error.code}). No payment sent."
            try:
                header, = error.headers.get_all("Payment-Required", [])
                offer = pay.quote(pay.decode(header), URL)
                price = Decimal(offer["amount"]).scaleb(-6).normalize()
            except (AttributeError, KeyError, TypeError, ValueError, RecursionError):
                return "Auto Router returned no valid Base USDC quote. No payment sent."
            return f"Auto Router quoted {price:f} USDC on Base. No payment sent."
    except (OSError, http.client.HTTPException):
        return "Could not reach Auto Router. No payment sent."
