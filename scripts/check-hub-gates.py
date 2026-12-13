"""Check unsigned x402 quotes on read-only hub calls over HTTP and MCP."""
import json
import sys
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from emin import mote, pay

HUB = "https://tools.paymentrequired.com"
READS = {"memory.recall": {"term": "synthetic-gate-test"}, "memory.wake": {},
         "tasks.events": {}, "tasks.list": {}, "tasks.status": {"id": "synthetic-gate-test"}}


def post(url, payload, headers=None):
    req = urllib.request.Request(url, json.dumps(payload).encode(),
                                 {"Content-Type": "application/json", **(headers or {})})
    return urllib.request.build_opener(pay.Direct).open(req, timeout=45)


def handshake(payload, headers):
    with post(HUB + "/mcp", payload, headers) as response:
        return pay.read_response(response, payload), response.headers


def quote(url, name, payload, headers=None):
    # No wallet, payment, redirect, retry or reading unexpected private results.
    try:
        with post(url, payload, headers):
            raise ValueError("missing challenge")
    except urllib.error.HTTPError as error:
        with error:
            if error.code != 402:
                raise
            challenge = pay.decode(error.headers["Payment-Required"])
    binding = challenge["extensions"]["pr-bound-nonce"]
    if (binding["required"] is not True or binding["version"] != 1
            or challenge["resource"]["description"] != name):
        raise ValueError("unbound quote or wrong operation")
    return pay.quote(challenge, url)


def main():
    server = mote.Server(handshake)
    menu = server.tools()

    def check(item):
        index, name = item
        if name not in menu:
            return False, name, "unlisted"
        try:
            args = READS[name]
            http = quote(HUB + "/v1/" + name, name, args)
            payload = {"jsonrpc": "2.0", "id": index, "method": "tools/call",
                       "params": {"name": name, "arguments": args}}
            mcp = quote(HUB + "/mcp", name, payload, server.headers)
            if http != mcp:
                return False, name, "different offers"
            return True, name, http["amount"] + " micro-USDC"
        except urllib.error.HTTPError as exc:
            return False, name, "HTTP " + str(exc.code)
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
            return False, name, type(exc).__name__

    with ThreadPoolExecutor(max_workers=3) as pool:
        results = list(pool.map(check, enumerate(READS, server.n + 1)))
    for ok, name, note in results:
        print("PASS" if ok else "CHECK", name, note)
    return int(not all(ok for ok, _, _ in results))


if __name__ == "__main__":
    sys.exit(main())
