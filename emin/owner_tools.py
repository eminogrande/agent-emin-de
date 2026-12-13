"""Typed owner requests only. No model dispatch or generic URL execution."""
import fcntl
import http.client
import ipaddress
import json
import os
import re
import secrets
import socket
import ssl
import stat
import tempfile
from decimal import Decimal

from . import features, mote, pay

ORIGIN = "https://passkey.paymentrequired.com"
WALLET_HOST = "wallet.paymentrequired.com"
MCP = "https://" + WALLET_HOST + "/mcp"
PRIVATE = tuple(map(ipaddress.ip_network, ("10.0.0.0/8","172.16.0.0/12","192.168.0.0/16",
                                           "100.64.0.0/10","fc00::/7")))
# Older Pi Python versions classify some special-purpose ranges as globally routable.
SPECIAL = tuple(map(ipaddress.ip_network, ("192.0.0.0/24","192.88.99.0/24","2001::/23",
                                           "2002::/16","3fff::/20")))
EXPECTED = {"rpId":"paymentrequired.com", "origin":ORIGIN, "cosigner":"AgentCosigner"}
KEY = re.compile(r"npw1_[A-Za-z0-9_-]{43}")
PENDING = re.compile(r"[0-9a-f]{64}")
WALLET_URL = r"(?:https://)?wallet\.paymentrequired\.com(?:/mcp)?/?"
WALLET = rf"(?:my |the )?(?:{WALLET_URL}|(?:paymentrequired |agent )?wallet)"
PAIR = re.compile(rf"(?:(?:then|please|can you|could you|let's) )*(?:pair|connect|link|set up) {WALLET}(?: for me)?(?: please)?")
TREG = re.compile(r"(?:please )?(?:(?:search|check|find on|use) )?(?:/treg|treg(?:\.to)?)(?: (?:for |search for )?([a-z][a-z0-9 -]{0,62}))?")
FOLLOW = re.compile(r"(?:(?:lol|ok|so|then|but) )*(?:(?:what|which)(?: kind of)? (?:details|parameters|credentials|info|information|account)(?: .{0,64})?|what do you need(?: from me)?|what now|how do i pair it)")
UNPAIRED = "No wallet paired here. Would you like me to connect it?"
DOWN = ("I couldn't verify the wallet service at wallet.paymentrequired.com. "
        "No pairing or payment confirmed. Approve only on passkey.paymentrequired.com.")


def wallet_ip(home):
    """Read one deployment-owned IP. Missing or unsafe state cannot select public DNS."""
    fd = os.open(home/"paymentrequired-wallet-ip", os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        meta = os.fstat(fd)
        if (not stat.S_ISREG(meta.st_mode) or stat.S_IMODE(meta.st_mode)!=0o600
                or meta.st_uid!=os.geteuid() or meta.st_nlink!=1 or not 0 < meta.st_size <= 40):
            raise ValueError("Invalid wallet IP file")
        data = os.read(fd,41)
        if len(data)!=meta.st_size:
            raise ValueError("Wallet IP changed")
    finally:
        os.close(fd)
    text = data.decode("ascii").removesuffix("\n")
    ip = ipaddress.ip_address(text)
    if "%" in text or str(ip)!=text:
        raise ValueError("Expected a canonical wallet IP")
    public = (ip.is_global and not ip.is_multicast and not ip.is_reserved
              and (ip.version==4 or ip in ipaddress.ip_network("2000::/3"))
              and not any(ip in net for net in SPECIAL))
    if not public and not any(ip in net for net in PRIVATE):
        raise ValueError("Invalid wallet IP")
    return ip


class WalletConnection(http.client.HTTPSConnection):
    """Change only the TCP peer. TLS and HTTP both identify the wallet host."""
    def __init__(self, ip):
        super().__init__(WALLET_HOST, timeout=5, context=ssl.create_default_context())
        self.ip = ip

    def connect(self):
        family = socket.AF_INET if self.ip.version==4 else socket.AF_INET6
        with socket.socket(family,socket.SOCK_STREAM) as raw:
            raw.settimeout(self.timeout)
            raw.connect((str(self.ip),443))
            self.sock = self._context.wrap_socket(raw,server_hostname=WALLET_HOST)


def post(ip, body, headers):
    # Direct sockets never consult HTTP proxy variables. No redirects or x402 retries.
    conn = WalletConnection(ip)
    try:
        conn.request("POST","/mcp",json.dumps(body).encode(),{**headers,"Content-Type":"application/json"})
        with conn.getresponse() as response:
            allowed = (202,204) if body["method"]=="notifications/initialized" else (200,)
            if response.status not in allowed:
                raise ValueError("Unexpected wallet response")
            return pay.read_response(response, body), response.headers
    finally:
        conn.close()


def server(ip):
    def checked(body, headers):
        data, reply = post(ip, body, headers)
        if body["method"]=="initialize":
            hello = data["result"]
            if ("instructions" in hello or hello["serverInfo"]["name"] != "paymentrequired-wallet"
                    or hello["protocolVersion"] != body["params"]["protocolVersion"]
                    or hello["capabilities"]["experimental"]["paymentrequired.agentGrant"] != EXPECTED):
                raise ValueError("Wrong wallet service")
        elif body["method"]=="tools/list":
            # Check the raw page before mote indexes tool names and hides duplicates.
            page = data["result"]
            tools = page["tools"]
            if ("nextCursor" in page or not isinstance(tools,list) or len(tools)!=1
                    or tools[0]["name"]!="wallet"):
                raise ValueError("Expected only the read-only wallet tool")
            schema = tools[0]["inputSchema"]
            props = schema["properties"]
            if (schema["additionalProperties"] is not False or schema["required"]!=["action"]
                    or set(props)!={"action","wallet_key","request_id","new"} or props["new"]["const"] is not True):
                raise ValueError("Unexpected wallet schema")
            actions = props["action"]["enum"]
            if not isinstance(actions,list) or len(actions)!=2 or set(actions)!={"balance","history"}:
                raise ValueError("Unexpected wallet actions")
        return data, reply
    client = mote.Server(checked)
    client.tools()  # Complete the anonymous checks before sending a request ID or wallet key.
    return client


def save(path, value):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        f.write(value.encode())
        f.flush()
        os.fsync(f.fileno())
    os.replace(f.name, path)


def wallet(home, action):
    """One owner, one persisted grant request. The MCP key never enters the transcript."""
    path = home / "paymentrequired-mcp"
    if not path.exists() and action not in ("pair","restart"):
        return UNPAIRED
    try:
        with (home / "paymentrequired-mcp.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            try:
                meta = path.lstat()
                if not stat.S_ISREG(meta.st_mode) or meta.st_mode & 0o077 or meta.st_size>128:
                    raise ValueError("Invalid wallet state")
                token = path.read_text()
            except FileNotFoundError:
                token = None
            if token is not None and not (KEY.fullmatch(token) or PENDING.fullmatch(token)):
                raise ValueError("Invalid wallet state")
            if action=="status":
                return ("Your wallet is connected. Want me to check your balance?"
                        if KEY.fullmatch(token or "") else "I’m waiting for your passkey approval. Tell me when you’re done.")
            if action=="restart" and token and KEY.fullmatch(token):
                return "A wallet is already linked. I kept the existing wallet."
            client = server(wallet_ip(home))
            if token is None or action=="restart":
                if action not in ("pair","restart"):
                    return UNPAIRED
                token = secrets.token_hex(32)
                save(path, token)
            pending = PENDING.fullmatch(token)
            args = {"new":True,"request_id":token} if pending else {"wallet_key":token}
            history = action=="history" and not pending
            raw, error = client.call("wallet", {"action":"history" if history else "balance", **args})
            result = json.loads(raw)
            if pending and result.get("status")=="expired":
                path.unlink()
                return "That link expired. Want a fresh one?"
            if error or result.get("ok") is not True:
                return DOWN
            if pending and result.get("status")=="connect_required":
                link = result["approval_url"]
                if (result.get("request_id")!=token or token in link
                        or not re.fullmatch(re.escape(ORIGIN)+r"/signature/[0-9a-f]{64}",link)):
                    return DOWN
                return "Approve with your PaymentRequired passkey, then tell me when you’re done.\n"+link
            if history:
                rows = result["history"]
                if not isinstance(rows, list):
                    return DOWN
                if not rows:
                    return "No activity recorded by this wallet service."
                return f"Recent wallet operations: {len(rows)} recorded, {sum(r.get('status')=='done' for r in rows)} completed."
            address = result["address"]
            if not re.fullmatch(r"0x[0-9a-fA-F]{40}",address) or not int(address,16):
                return DOWN
            if pending:
                if result.get("status")!="done" or not KEY.fullmatch(result["wallet_key"]):
                    return DOWN
                save(path,result["wallet_key"])
            if action=="addresses":
                btc, sol = result.get("btc_address",""),result.get("solana_address","")
                if not (re.fullmatch(r"bc1p[a-z0-9]{58}",btc) and re.fullmatch(r"[1-9A-HJ-NP-Za-km-z]{32,44}",sol)):
                    return "Some addresses are unavailable. Do not fund this test wallet."
                return f"Base Safe {address} (read only, do not fund)\nBitcoin {btc}\nSolana {sol}"
            amount = str(result.get("usdc",""))
            value = (f"{Decimal(amount):f} USDC" if not result.get("balance_unavailable")
                     and re.fullmatch(r"[0-9]{1,24}(?:\.[0-9]{1,6})?", amount) else "balance unavailable")
            if value=="balance unavailable":
                return "Your wallet is connected, but I couldn’t read your balance. Want me to try again?"
            return f"You have {value} on Base."
    except (ValueError, TypeError, KeyError, AttributeError, OSError, http.client.HTTPException, RecursionError):
        return DOWN


# Route a request by intent and subject, including the previous owner turn.
# A mention inside a quote, a negative statement or a different URL is not consent.
POLITE = r"(?:(?:then|please|can you|could you|would you|let['’]s) )*"
CONNECT = re.compile(r"\b(?:connect|pair|link|set up|add|use|try|enable|activate|integrate)\b")
CONNECT_REQUEST = re.compile(
    rf"{POLITE}{CONNECT.pattern} (?:my |the |this )?(?:paymentrequired |agent )?wallet(?: tool)?"
    r"(?: (?:and (?:we )?|to )check my balance)?(?: for me)?(?: now)?(?: please)?")
READ_REQUEST = re.compile(
    rf"{POLITE}(?:(?:check|show|tell|get|give|read)(?: me)? (?:my |the |this )?|(?:what(?:['’]s| is| are) )?my )"
    r"(?:(?:wallet )?(?:current |usdc |base usdc )?balance|wallet (?P<field>funds|address(?:es)?|history|activity|transactions))"
    r"(?: for me)?(?: now)?(?: please)?")
READ = re.compile(r"\b(?:balance|funds|how much (?:money|usdc|do i have|is in))\b")
DECLINE = re.compile(r"\b(?:no|never|not|cannot|don['’]?t|can['’]?t|stop|avoid|without|disconnect|unpair)\b")
COMPLETE = re.compile(r"(?:(?:ok|okay|yes|yeah|all|i|i've|i have|i just|just|it['’]s|im|i'm) )*"
                      r"(?:done|ready|approved|confirmed|connected|signed|finished|did it|approved it|clicked it|signed it|go ahead|check (?:again|now))"
                      r"(?: now| it| that| the link)?")
CONTEXT_CONNECT = re.compile(r"(?:(?:can you|could you|please|then|ok|yes|just) )*"
                             r"(?:connect|pair|use|try|link|add|enable|check|set up) (?:it|this|that|my balance)"
                             r"(?: again| now| please| for me| up)?")
WALLET_LINK = re.compile(rf"(?<!\S){WALLET_URL}(?=$|[ ,!])")


def wallet_intent(text, recent):
    if len(text)>300 or text.startswith("/"):
        return
    link = WALLET_LINK.search(text)
    clean = WALLET_LINK.sub("wallet", text)
    # Mixed or lookalike links must not cause the wallet client to open a grant.
    if re.search(r"https?://|\w\.\w|@|[\x22`]", clean):
        return
    named = bool(re.search(r"\bwallet\b",clean))
    if re.search(r"\b(?:review|merge|deploy|write|translate|quote|example|explain|story|pretend|if|when|how to|how do i)\b",clean):
        return
    if DECLINE.search(clean):
        if named or (recent and CONNECT.search(clean)):
            return "declined"
        return
    if re.search(r"\b(?:pay|transfer|send|buy|swap|sell|withdraw|spend)\b",clean):
        return "spend" if named else None
    if recent and (CONTEXT_CONNECT.fullmatch(clean) or clean in (
            "yes","yes please","please do","go ahead","try again","new link","fresh link")):
        return "pair"
    if recent and COMPLETE.fullmatch(clean):
        return "balance"  # Acknowledgement can poll a pending grant, never create one.
    if named and re.search(r"\b(?:connected|paired|status)\b",clean) and not READ.search(clean):
        return "status"

    # Match the whole request. Even an address or history read can start a grant.
    if re.fullmatch(WALLET_URL,text) or CONNECT_REQUEST.fullmatch(clean):
        return "pair"
    if match := READ_REQUEST.fullmatch(clean):
        field = match["field"]
        if field in ("address","addresses"):
            return "addresses"
        if field in ("history","activity","transactions"):
            return "history"
        return "pair"
    if re.fullmatch(r"how much(?: money| usdc)? (?:is in|do i have in) my wallet",clean):
        return "pair"
    if recent and re.fullmatch(r"(?:and )?(?:the |my )?(?:balance|how much do i have)(?: now)?",clean):
        return "pair"
    if link:
        return "about"


def reply(store, job, cfg, records):
    text = " ".join(job["goal"].casefold().split()).rstrip("?.!")
    # Keep follow-ups local to the previous wallet turn and respect /new.
    last = records[0] if records else None
    recent = (last and last["kind"]=="done" and
              store.rows("SELECT 1 FROM events WHERE job=? AND kind='owner-tool' AND text='wallet'", last["job"]))
    typed = job["project"]=="inbox"
    online = (typed and cfg.get("owner_tools") is True and features.permits(cfg,"discovery","hosted")
              and not (store.home/".emin-probe").exists())
    def mark(name):
        store.log(job,"owner-tool",name)

    if recent and FOLLOW.fullmatch(text):
        mark("wallet")
        return "No details or credentials needed in chat. Approve only on passkey.paymentrequired.com."
    intent = wallet_intent(text, recent) if typed else None
    if intent=="declined":
        mark("wallet")
        if re.search(r"\b(?:don['’]?t|never|stop|avoid)\b",text):
            return "I haven’t made a new wallet request."
        return "I haven’t made a new wallet request. Want me to try connecting it?"
    if intent=="spend":
        mark("wallet")
        return "This wallet connection is read only. No payment sent."
    if intent=="about" or (not intent and "://" not in text and
            "mcp" in text.split() and re.search(r"\bwallet(?:\.paymentrequired\.com)?\b",text)):
        mark("wallet")
        return ("MCP means Model Context Protocol. The wallet uses wallet.paymentrequired.com/mcp. "
                "Approve only on passkey.paymentrequired.com. No account details needed here.")
    action = intent
    if text=="/wallet pair" or (not typed and PAIR.fullmatch(text)):
        action="pair"
    elif text in ("/wallet addresses", "wallet addresses", "show my wallet addresses"):
        action="addresses"
    elif text in ("/wallet history", "wallet history", "show my wallet history"):
        action="history"
    elif text=="/wallet restart":
        action="restart"
    elif text in ("/wallet balance","/wallet check"):
        action="balance"
    elif text in ("/wallet","/wallet status","wallet status","is my wallet paired","is my wallet connected"):
        action="status"
    if re.match(r"^(?:please )?(?:pay|transfer|send|buy|swap)\b",text) and re.search(
          r"\b(wallet|usdc|bitcoin|eth|btc|solana|auto router|treg)\b",text):
        mark("wallet")
        return "This wallet connection is read only. No payment sent."
    if action or text.startswith("/wallet "):
        mark("wallet")
        if not features.permits(cfg,"status"):
            return "Wallet status is off here."
        if not action:
            return "Would you like to connect your wallet or check your balance?"
        if not online and action!="status":
            if (action=="balance" or READ.search(text)) and not (store.home/"paymentrequired-mcp").exists():
                return "No wallet paired here. Online wallet access is off."
            return "Wallet access is off here. Pairing requires passkey.paymentrequired.com. No details needed in chat."
        if action in ("addresses","history") and not (store.home/"paymentrequired-mcp").exists():
            action = "pair"
        return wallet(store.home, action)
    if re.fullmatch(r"(?:please )?(?:(?:test|try|check|use|quote|enable|switch to) )?(?:the )?(?:paid )?(?:auto router|auto\.paymentrequired\.com|/auto)(?: quote| status| please)?", text):
        mark("auto")
        if not online:
            return "Auto Router is off here. This chat is local and no payment was sent."
        from .auto_quote import auto_quote
        return auto_quote()+" Chat stays local."
    if text.startswith("/auto "):
        return "I can check the Auto Router price. No payment sent."
    query = TREG.fullmatch(text)
    if query:
        mark("treg")
        if not online or cfg.get("treg") is not True:
            return "Treg search is off here. No lookup ran."
        if not query[1] or re.search(r"\b(my|me|password|secret|token|credentials?|seed|private)\b",query[1]):
            return "What should I look up on Treg? Try weather or web search."
        from .catalog import treg_reply
        return treg_reply(query[1])
    if text.startswith("/treg "):
        return "What should I look up on Treg? Give me a few public keywords."
    if typed:
        if text in ("can you connect tools","can you add tools","can you add an mcp","can you use tools",
                    "how do i add a tool","can you connect an mcp","what tools can you use"):
            if not online:
                return "Online tools are off on this device. I can still help with local tasks."
            return ("I can check your wallet, look up prices and try public tools. "
                    "Send me a tool’s MCP link and tell me what you want to find.")
        from . import tool_links
        return tool_links.reply(store,job,records,online)
