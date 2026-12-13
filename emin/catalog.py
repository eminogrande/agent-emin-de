"""Discover just enough for one job. Only previously returned offers are callable."""
import ipaddress
import json
import math
import re
import socket
import urllib.parse
import urllib.request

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
    **{"mail."+a: ("mail", "/v1/"+a, "email inbox") for a in
        ("create_inbox","read_inbox","get_conversation","send_email")},
}
HUB = {
    "memory.note":"text up to 280 bytes, no secrets", "memory.recall":"term to find", "memory.wake":"{} recent notes",
    "agents.create":"role pma or ewa, task, optional at Unix time. isolated Orb",
    "agents.steer":"id task", "tasks.create":"operation reminder or github.issues or github.repos or gmail.search, args, at Unix seconds, interval seconds, runs, optional until",
    "tasks.events":"after sequence", "tasks.list":"{} saved schedules", "github.repos":"{} list repositories",
    "github.review":"repo owner/name, path, task. Read-only Orb. Poll tasks.status with id.",
    "github.issues":"repo owner/name", "github.create_issue":"repo owner/name, title, optional body. Publishes.",
    "gmail.search":"query", "gmail.read":"id from gmail.search", "gmail.send":"to, subject, body. Sends now.",
    **{s+".connect":"return authorization URL" for s in ("github","gmail")},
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


def treg_search(terms):
    """Read only public catalog metadata. Treg prices are estimates, not x402 offers."""
    if not re.fullmatch(r"[a-z]{1,24}(?: [a-z]{1,24}){0,3}", terms):
        return "Use treg followed by one to four public keywords."
    url = "https://treg.to/catalog/search?" + urllib.parse.urlencode({"q":terms, "limit":8})
    req = urllib.request.Request(url, headers={"Accept":"application/json"})
    try:
        with urllib.request.build_opener(pay.Direct).open(req, timeout=20) as response:
            rows = json.loads(response.read(512000))["results"]
        if not isinstance(rows, list):
            raise ValueError()
    except (OSError, ValueError, KeyError, TypeError):
        return "Treg directory unavailable"
    matches = []
    for row in rows:
        if not isinstance(row, dict) or row.get("platform_eligible") is not True or row.get("superseded_by"):
            continue
        name, cost = row.get("id"), row.get("cost")
        if not isinstance(name, str) or not re.fullmatch(r"[a-zA-Z0-9_.-]{1,120}", name) or not isinstance(cost, dict):
            continue
        amount = cost.get("usd")
        if type(amount) not in (int, float) or not 0 < amount < math.inf:
            continue
        matches.append({"name":name,"usd_estimate":amount})
        if len(matches) == 3:
            break
    return json.dumps({"source":"treg","callable":False,"matches":matches}, separators=(",",":"))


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
        connector = re.search(r"\b(github|gmail)\b", query)
        # A short operation name like "review" still needs the live hub menu.
        short = {k for k in HUB if k.startswith(("github.", "gmail.")) and k.split(".")[1] == query}
        if (connector or short) and self.cfg.get("hub") and not self.checked:
            self.available()
        if short and self.cfg.get("hub"):
            matches = sorted(short.intersection(self.local))
            if not matches:
                return "Unavailable here. No call was made."
            for key in matches:
                self.discover_local(key)
            return json.dumps([{"id":k,"usage":self.local[k][1]} for k in matches], separators=(",",":"))
        if connector and not any(k.startswith(connector[1]+".") for k in self.local):
            return "Unavailable here. No call was made."
        if self.worker:
            if query.split(".")[0] in ("browser","vault","mail"):
                return "Owner only. No call was made."
            if self.cfg.get("hub") and not self.checked and query not in DIRECT:
                self.available()
        if (self.worker or connector) and query in HUB and query not in self.local:
            return "Unavailable here. No call was made."
        if query in self.local:
            self.discover_local(query)
            return json.dumps([{"id":query,"usage":self.local[query][1]}], separators=(",",":"))
        terms = set(query.replace("."," ").split())
        matches = []
        for key,(url,usage) in self.local.items():
            if not self.checked and key.startswith(("github.", "gmail.")):
                continue
            words = set((key+" "+usage).lower().replace("."," ").replace("_"," ").split())
            score = len(words & terms)
            if score:
                matches.append((-score,key,usage,url))
        result = []
        for _,key,usage,url in sorted(matches)[:3]:
            self.offers[key] = {"url":url,"x402":True}
            result.append({"id":key,"usage":usage})
        if not connector and self.cfg.get("circle") and len(result)<3:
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

