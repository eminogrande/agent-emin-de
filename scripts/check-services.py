"""Public smoke probes. Never load a wallet, sign, follow redirects or retry."""
import json
import sys
import time
import urllib.error
import urllib.request
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from emin import mote, pay

HUB = "https://tools.paymentrequired.com"
REQUIRED = {"memory.note", "memory.recall", "tasks.create", "tasks.events"}
QUOTES = {"browser": {"profile":"test-portal", "request_id":str(uuid.uuid4())},
          "vault": {}, "memory": {"term":"sample-check"}}


def check(name, url):
    body = QUOTES.get(name)
    if name in ("starter", "paid"):
        body = {"model":"auto" if name=="paid" else "free",
                "messages":[{"role":"user","content":"Reply with OK."}],
                "max_tokens":32, "stream":False}
    client = urllib.request.build_opener(pay.Direct)
    status = None

    def send(payload, headers=None):
        nonlocal status
        req = urllib.request.Request(url, json.dumps(payload).encode() if payload is not None else None,
                                     {"Content-Type":"application/json", **(headers or {})})
        resp = client.open(req, timeout=45 if name.startswith("list/") else 12)
        status = resp.status
        return resp

    try:
        if name == "mcp" or name.startswith("list/"):
            def post(data, headers):
                with send(data, headers) as response:
                    return pay.read_response(response, data), response.headers
            names = set(mote.Server(post).tools())
            if name.startswith("list/"):
                return bool(names), json.dumps(sorted(names))[:500]
            return REQUIRED <= names, f"{len(names)} advertised tools"
        with send(body) as response:
            data = response.read(512000)
        if name == "starter":
            choice = json.loads(data)["choices"][0]
            ok = (choice.get("finish_reason") == "stop" and not choice["message"].get("tool_calls")
                  and choice["message"]["content"].strip().upper().rstrip(".!") == "OK")
        elif name == "tools":
            names = {x["name"] for x in json.loads(data)}
            return REQUIRED <= names, f"{len(names)} advertised tools"
        elif name == "wallet":
            ok = b'form id="wallet"' in data and b'/passkey.js' in data
        else:
            ok = False  # A paid operation should have challenged this unsigned request.
        return status == 200 and ok, f"HTTP {status}"
    except urllib.error.HTTPError as exc:
        with exc:
            if exc.code == 402 and (name in QUOTES or name == "paid"):
                try:
                    q = pay.quote(pay.decode(exc.headers.get("Payment-Required", "")), url)
                    return True, f"quote only · {int(q['amount'])/1_000_000:g} USDC"
                except (KeyError, ValueError, TypeError, AttributeError):
                    return False, "HTTP 402 · incompatible quote"
            return False, f"HTTP {exc.code}"
    except Exception as exc:
        return False, type(exc).__name__


def probe(item):
    name, url = item
    start = time.monotonic()
    ok, reason = check(name, url)
    print("PASS" if ok else "CHECK", name, reason, f"{time.monotonic()-start:.2f}s", flush=True)
    return ok


if __name__ == "__main__":
    endpoints = {"wallet":"https://wallet.paymentrequired.com/register",
                 "tools":HUB+"/tools.json", "mcp":HUB+"/mcp", "memory":HUB+"/v1/memory.recall",
                 "vault":"https://vault.paymentrequired.com/vault/list",
                 "browser":"https://browser.paymentrequired.com/v1/browser/open",
                 "starter":"https://auto.paymentrequired.com/v1/free/chat/completions",
                 "paid":"https://auto.paymentrequired.com/v1/chat/completions"}
    if sys.argv[1:]==["--inventory"]:
        # Only the public first-party MCP addresses from the published directory.
        services="wallet banking iban calls router remit mail inbox vault buybitcoin tools"
        endpoints={"list/"+k:f"https://{k}.paymentrequired.com/mcp" for k in services.split()}
    elif sys.argv[1:]:
        sys.exit("Usage: python scripts/check-services.py [--inventory]")
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(probe, endpoints.items()))
    sys.exit(int(not all(results)))
