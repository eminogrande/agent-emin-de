"""Discover just enough for one job. Only previously returned offers are callable."""
import http.client
import ipaddress
import json
import re
import socket
import urllib.error
import urllib.parse
import urllib.request
from itertools import islice

from . import features, pay

CIRCLE = "https://api.circle.com/v2/x402/discovery/resources"
ROOT = "https://{}.paymentrequired.com"
# Vault, mailbox and browser session capabilities never enter a model turn.
OWNER_ONLY_HOSTS = {"vault.paymentrequired.com", "browser.paymentrequired.com", "mail.paymentrequired.com"}
# A first-party REST endpoint is preferable to downloading an entire MCP schema set.
DIRECT = {
    "browser.open": ("browser", "/v1/browser/open", "profile: saved browser name"),
    "calls.place": ("calls", "/call", "to (international phone), goal. Calls now."),
    "vault.list": ("vault", "/vault/list", "{} list saved IDs"),
    "vault.get": ("vault", "/vault/get", "id: read private record"),
    "vault.put": ("vault", "/vault/put", "type: contact|login|agent-memory, data: object, id optional"),
    "mail.create_inbox": ("mail", "/v1/create_inbox", "{} create a private address. Keep mailbox_key private."),
    "mail.read_inbox": ("mail", "/v1/read_inbox", "mailbox_key, optional limit. List conversations."),
    "mail.get_conversation": ("mail", "/v1/get_conversation", "mailbox_key, conversation_id from read_inbox"),
    "mail.send_email": ("mail", "/v1/send_email", "mailbox_key, to, subject, text. Sends now."),
}
HUB = {
    "memory.wake":"{} recent notes", "memory.recall":"term to find notes", "memory.note":"save text up to 280 bytes, no secrets",
    "agents.create":"role pma or ewa, task, optional at Unix time. isolated Orb",
    "agents.steer":"id task",
    "tasks.list":"{} saved schedules", "tasks.events":"after sequence, returns results",
    "tasks.create":"operation reminder or github.issues or github.repos or gmail.search, args, at Unix seconds, interval seconds, runs, optional until",
    "github.repos":"{} list repositories",
    "github.review":"repo owner/name, path, task. Read-only Orb. Poll tasks.status with id.",
    "github.issues":"repo owner/name, list issues", "github.create_issue":"repo owner/name, title, optional body. Publishes.",
    "gmail.search":"query to find emails", "gmail.read":"id from gmail.search",
    **{s+".connect":"{} get a link for the owner to approve" for s in ("github","gmail")},
    "gmail.send":"to, subject, body. Sends now.",
    **{"tasks."+a:"id from tasks.list" for a in ("status","pause","resume","stop")},
}


def public(url):
    u = urllib.parse.urlsplit(url)
    if u.scheme!="https" or not u.hostname or u.username or u.password or u.port not in (443,None) or u.fragment:
        raise ValueError("Public HTTPS required")
    ips = socket.getaddrinfo(u.hostname,443,type=socket.SOCK_STREAM)
    if not ips or not all(ipaddress.ip_address(r[4][0]).is_global for r in ips):
        raise ValueError("External service needs public addresses")


def private_target(url):
    host = urllib.parse.urlsplit(url).hostname or ""
    host = urllib.parse.unquote(host).encode("idna").decode("ascii").lower().rstrip(".")
    return host in OWNER_ONLY_HOSTS


def owner_guard(url, operation=""):
    """Refuse before buying a result that would put owner secrets in a model turn."""
    if not isinstance(operation, str) or private_target(url) or operation.lower().startswith(("vault.", "browser.", "mail.")):
        raise ValueError("Vault, mailbox keys and browser sessions stay with the owner. No request was sent.")


def circle(query):
    url = CIRCLE + "?" + urllib.parse.urlencode({"query":query[:120],"limit":12,"siwx":"false"})
    req = urllib.request.Request(url,headers={"Accept":"application/json","User-Agent":"PaymentRequired/1"})
    with urllib.request.build_opener(pay.Direct).open(req,timeout=5) as r:
        data = json.loads(r.read(1000000))
    for item in data.get("items",[]):
        meta = item.get("metadata") or {}
        url = item.get("resource")
        if not isinstance(url,str) or not url.startswith("https://") or meta.get("method","GET").upper()!="POST":
            continue
        try:
            offer = pay.quote({"x402Version":2,"resource":{"url":url},"accepts":item.get("accepts",[])},url)
        except (ValueError,TypeError,KeyError):
            continue
        yield url, str(meta.get("description",""))[:180], offer["amount"], offer["payTo"]


TREG_SAMPLE = "perplexity.web.search.fast"


def _treg_listings(terms):
    url = "https://treg.to/catalog/search?" + urllib.parse.urlencode({"q":terms, "limit":8})
    req = urllib.request.Request(url, headers={"Accept":"application/json"})
    with urllib.request.build_opener(pay.Direct).open(req, timeout=8) as response:
        rows = json.loads(response.read(512000))["results"]
    if not isinstance(rows, list):
        raise ValueError()
    for row in rows:
        if not isinstance(row, dict) or row.get("platform_eligible") is not True or row.get("superseded_by"):
            continue
        name, cost = row.get("id"), row.get("cost")
        if not isinstance(name, str) or not re.fullmatch(r"[a-zA-Z0-9_.-]{1,120}", name) or not isinstance(cost, dict):
            continue
        amount, trial = cost.get("usd"), cost.get("trial_calls_per_team_day")
        if type(amount) not in (int, float) or not 0 <= amount < 10**12:
            continue
        free = amount == 0 and cost.get("type") == "free"
        if terms == "free" and not free:
            continue
        listing = {"name":name,"usd_estimate":amount}
        if free:
            listing["requires_account"] = True
        elif amount == 0:
            if type(trial) is not int or not 0 < trial < 10**9:
                continue
            listing["trial_calls_per_team_day"] = trial
        wallet = row.get("wallet")
        if isinstance(wallet, dict) and type(wallet.get("payable")) is bool:
            listing["wallet_payable"] = wallet["payable"]
            if wallet["payable"]:
                protocols = wallet.get("protocols")
                if isinstance(protocols, list):
                    listing["x402_listed"] = "x402" in protocols
                minimum = wallet.get("minimum_payment_micro")
                if type(minimum) is int and 0 < minimum < 10**18:
                    listing["wallet_minimum_micro"] = minimum
                    listing["wallet_minimum_usd"] = minimum / 1_000_000
            elif wallet.get("reason") in ("free","routed","usage_priced"):
                listing["requires_account"] = True
        yield listing


def _treg_quote():
    # Only the fixed public sample may reach /call. Never execute a catalog template.
    if not any(row["name"] == TREG_SAMPLE and row["usd_estimate"] > 0 and row.get("x402_listed")
               for row in _treg_listings("web search")):
        raise ValueError()
    url = "https://treg.to/call/" + TREG_SAMPLE
    sample = {"query":"IANA reserved example domains","search_type":"fast","max_results":3}
    req = urllib.request.Request(url, json.dumps(sample).encode(),
        headers={"Accept":"application/json","Content-Type":"application/json"})
    try:
        with urllib.request.build_opener(pay.Direct).open(req, timeout=8):
            raise ValueError()
    except urllib.error.HTTPError as error:
        with error:
            if error.code != 402:
                raise ValueError()
            offer = pay.quote(pay.decode(error.headers["Payment-Required"]),url)
            detail = json.loads(error.read(16384))["detail"]
    amount, estimate = int(offer["amount"]), detail["estimated_cost_micro"]
    if (detail["error"] != "payment_required" or detail["endpoint_id"] != TREG_SAMPLE
            or type(detail["amount_micro"]) is not int or detail["amount_micro"] != amount
            or type(estimate) is not int or not 0 <= estimate <= amount):
        raise ValueError()
    return {"name":TREG_SAMPLE,"micro_usdc":amount,"estimated_cost_micro":estimate}


def treg_search(terms):
    """Look up public metadata or request one unsigned sample quote. Never create an offer."""
    if not re.fullmatch(r"[a-z]{1,24}(?: [a-z]{1,24}){0,3}", terms):
        return "Use treg followed by one to four public keywords."
    quote = terms == "quote web search"
    result = {"source":"treg","callable":False}
    try:
        if quote:
            result["quote"] = _treg_quote()
        else:
            result["matches"] = list(islice(_treg_listings(terms),3))
    except (OSError, http.client.HTTPException, ValueError, KeyError, TypeError, AttributeError, RecursionError):
        return "Treg quote unavailable" if quote else "Treg directory unavailable"
    return json.dumps(result, separators=(",",":"))


def _treg_units(micro):
    return f"{micro // 1_000_000}.{micro % 1_000_000:06d}".rstrip("0").rstrip(".")


def treg_reply(terms):
    """Plain text for an opted-in hosted lookup. Only selected fields enter chat."""
    response = treg_search(terms)
    if not response.startswith("{"):
        return response
    result = json.loads(response)
    if "quote" in result:
        quote = result["quote"]
        return (f"Perplexity Fast sample on Treg estimates ${_treg_units(quote['estimated_cost_micro'])} "
                f"and requests {_treg_units(quote['micro_usdc'])} USDC on Base. No payment sent.")
    lines = []
    for row in result["matches"]:
        label = re.sub(r"[_.-]+"," ",row["name"]).strip()
        if "trial_calls_per_team_day" in row:
            price = f"{row['trial_calls_per_team_day']} trial calls per team per day"
        else:
            price = f"${row['usd_estimate']:g} estimated" if row["usd_estimate"] else "free"
        if row.get("requires_account"):
            price += ", Treg account required"
        elif "wallet_minimum_micro" in row:
            price += f", ${_treg_units(row['wallet_minimum_micro'])} wallet minimum"
        lines.append(f"{label} — {price}")
    return "Treg listings\n" + "\n".join(lines) if lines else "No matching Treg listings."


class Catalog:
    def __init__(self, cfg, *, worker=False):
        self.worker = worker
        self.checked = False
        self.cfg, self.offers = cfg, {}
        self.local = {}
        if cfg.get("paymentrequired"):
            self.local.update({k:(ROOT.format(host)+path,desc) for k,(host,path,desc) in DIRECT.items()
                               if not worker or host not in ("vault","browser","mail")})
        if cfg.get("hub"):
            for key, usage in HUB.items():
                if key.startswith("memory.") and (cfg.get("memory") != "hosted" or
                                                    not features.permits(cfg, "memory", "hosted")):
                    continue
                if key.startswith("tasks.") and not features.permits(cfg, "reminders", "hosted"):
                    continue
                self.local[key] = (cfg["hub"].rstrip("/")+"/v1/"+key, usage)

    def discover_local(self,op):
        if op.startswith(("github.", "gmail.")) and self.cfg.get("hub") and not self.checked:
            self.available()
        if op not in self.local:
            raise ValueError("Unknown or disabled operation")
        self.offers[op] = {"url":self.local[op][0],"x402":True}

    def available(self):
        # Intersect known contracts with names only. Never import remote URLs or prose.
        url = self.cfg["hub"].rstrip("/")+"/tools.json"
        try:
            with urllib.request.build_opener(pay.Direct).open(url,timeout=20) as response:
                menu = json.loads(response.read(256000))
            enabled = {r["name"] for r in menu if isinstance(r,dict) and isinstance(r.get("name"),str)}
        except (OSError,ValueError,TypeError):
            enabled = set()
        for name in HUB.keys() - enabled:
            self.local.pop(name,None)
        if "tasks.create" in self.local:
            reads = ["reminder {text}"] + [op+" "+args for op,args in (
                ("github.issues","{repo}"),("github.repos","{}"),("gmail.search","{query}")) if op in enabled]
            self.local["tasks.create"] = (self.local["tasks.create"][0],
                "operation + args: "+", ".join(reads)+". at Unix seconds. Repeats: runs 1-365, interval >=60s. Optional until substring. Prepaid.")
        self.checked = True

    def discover(self,query):
        if not features.permits(self.cfg, "discovery", "hosted"):
            return "Online discovery is off."
        query = query.strip().lower()
        if re.match(r"treg\b", query):
            if self.cfg.get("treg") is not True:
                return "Treg discovery is off."
            return treg_search(query[4:].strip())
        # Accept both "github review" and "github.review". Match names before
        # descriptions so gmail.search never advertises a prepaid schedule.
        group, _, action = query.partition(" ")
        named = group + "." + "_".join(action.split())
        if named in HUB or named in DIRECT:
            query = named
        service = group.partition(".")[0]
        if self.worker and service in ("browser","vault","mail"):
            return "Owner only. No call was made."
        connector = re.search(r"\b(github|gmail)\b", query)
        short = [k for k in HUB if k.split(".")[1] == query]
        if self.cfg.get("hub") and not self.checked and (connector or
                any(k.startswith(("github.", "gmail.")) for k in short) or
                (self.worker and query not in DIRECT)):
            self.available()
        if short:
            choices = [k for k in short if k in self.local]
            if not choices:
                return "Unavailable here. No call was made."
            if len(short) > 1:
                return "Specify the service. Find " + " or ".join(choices) + "."
            query = choices[0]
        if query in self.local:
            self.discover_local(query)
            return json.dumps([{"id":query,"usage":self.local[query][1]}], separators=(",",":"))
        if connector:
            service = connector[1]
        scoped = any(k.startswith(service+".") for k in (*HUB, *DIRECT))
        if scoped and (query.startswith(service+".") or not any(k.startswith(service+".") for k in self.local)):
            return "Unavailable here. No call was made."
        terms = set(query.replace("."," ").split())
        matches = []
        for key,(url,usage) in self.local.items():
            if scoped and not key.startswith(service+"."):
                continue
            if not self.checked and key.startswith(("github.", "gmail.")):
                continue
            words = set((key+" "+usage).lower().replace("."," ").replace("_"," ").split())
            score = len(words & terms)
            if score:
                matches.append((score,key,usage,url))
        result = []
        for _,key,usage,url in sorted(matches, key=lambda row: -row[0])[:3]:
            self.offers[key] = {"url":url,"x402":True}
            result.append({"id":key,"usage":usage})
        if not scoped and self.cfg.get("circle") and len(result)<3:
            try:
                for url,desc,amount,to in circle(query):
                    if private_target(url) or any(x["url"]==url for x in self.offers.values()):
                        continue
                    key = "circle-"+str(len(self.offers))
                    self.offers[key] = {"url":url,"x402":True,"external":True,"price":amount,"payee":to}
                    result.append({"id":key,"url":url,"description":desc,"micro_usdc":amount})
                    if len(result)==3:
                        break
            except (OSError,ValueError,KeyError,TypeError,AttributeError):
                if not result:
                    return "External directory unavailable"
        return json.dumps(result, separators=(",",":"))

    def use(self,store,job,agent,offer,args,*,owner=False):
        if not isinstance(args,dict) or offer not in self.offers:
            raise ValueError("Discover the operation first")
        spec = self.offers[offer]
        if not owner:
            owner_guard(spec["url"], offer)
        if spec.get("external"):
            public(spec["url"])
        if (offer=="browser.open" or offer.startswith("mail.")) and "request_id" not in args:
            import uuid
            args = dict(args,request_id=str(uuid.uuid4()))
        store.log(job,"tool",agent+" / "+offer)
        value = pay.post(store,job,agent,spec,args,timeout=35)[0]
        if isinstance(value,dict) and not spec.get("external") and not private_target(spec["url"]):
            link = value.get("approval_url") or (value.get("url") if value.get("state")=="needs_owner" else None)
            if isinstance(link,str) and link.startswith("https://"):
                store.log(job,"attention","Owner action required · "+link)
        return json.dumps(value,ensure_ascii=False)

