"""Typed owner MCP links. Save endpoint and names only, never derive arguments from chat history."""
import json
import re
from urllib.parse import urlsplit

from . import remote_mcp

URL = re.compile(r"(?<!\S)(?:https?://\S+|(?:[a-z0-9-]+\.)+[a-z]{2,}(?:/\S*)?)(?=$|\s)", re.I)
SETUP = set("please can could you add use connect to try test check remember save install this the a an mcp server link tool endpoint".split())
USE = re.compile(r"(?:(?:can you|could you|please) )?(?:try|test|use|run|check|ask|connect|enable) (?:the )?([\w. -]+?)(?: (?:for|with|about|on) (.+))?", re.I)
FOLLOW = re.compile(r"(?:what about|look up|search for|find|how about|search) (.+)", re.I)
REFERENCES = {"it", "this", "that", "this tool", "that tool", "tool", "it please", "it now", "it again"}
KEYWORDS = re.compile(r"[a-z]{1,24}(?: [a-z]{1,24}){0,3}", re.I | re.ASCII)
PRIVATE = re.compile(r"\b(my|me|mine|our|last|previous|this|that|it|above|history|chat|inbox|notes?|messages?|private|secret|password|token|key|wallet|seed|pin|credentials?|address|email|phone|account|balance|send|pay|buy|order|delete|transfer)\b", re.I)
SAFE = re.compile(r"\b(?:get|read|lookup|search|find|list|show|fetch|check|query|weather|forecast|time|status|ping|echo|price|news|wiki|translate|define|convert|web search|current|public)\b")
UNSAFE = re.compile(r"\b(pay|paid|payment|billing|purchase|buy|book|order|delete|send|write|post|upload|transfer|swap|sell|create|update|remove|add|sign|wallet|execute|run|shell|email|private|auth|token|keys?|secret|x402|credits?)\b")
FIELDS = {"query", "question", "q", "term", "keywords", "search", "text", "message", "location", "place",
          "city", "country", "topic", "symbol", "word", "name", "timezone", "keyword"}
OFF = "MCP discovery is off here. No lookup ran."
HINT = "Use one to four public keywords only."


def words(name):
    return re.sub(r"[._-]+", " ", re.sub(r"([a-z])([A-Z])", r"\1 \2", name)).casefold()


def simple(tool):
    """Admit a read with zero inputs or one explicit, ordinary string field."""
    name = tool["name"]
    hints = tool.get("annotations") or {}
    schema = tool["inputSchema"]
    fields = schema.get("properties", {})
    required = schema.get("required", [])
    if (not re.fullmatch(r"[A-Za-z][A-Za-z0-9._-]{0,55}", name)
            or not SAFE.search(words(name)) or UNSAFE.search(words(name))
            or hints.get("readOnlyHint") is not True or hints.get("destructiveHint", False) is not False
            or any(k in obj for obj in (tool, hints) for k in ("cost", "price", "payment", "paid"))
            or re.search(r"\b(paid|payment|x402|credits?|fee)\b|\$\d", tool.get("description") or "", re.I)
            or schema.get("type") != "object" or not isinstance(fields, dict)
            or any(k in schema for k in ("anyOf", "oneOf", "allOf", "$ref"))):
        return
    if not fields and required == []:
        return name, None
    if len(fields) == 1:
        key, spec = next(iter(fields.items()))
        if key in FIELDS and remote_mcp.accepts_text(spec) and required in ([], [key]):
            return name, key


def aliases(name):
    label = words(name)
    return {label, label.removeprefix("get "), label.removeprefix("current ")}


def saved(store, records, target):
    recent = target in REFERENCES
    if recent:
        if not records or records[0]["kind"] != "done":
            return []
        rows = store.rows("SELECT text FROM events WHERE job=? AND kind='mcp-link'", records[0]["job"])
    else:
        rows = store.rows("""SELECT text FROM events WHERE kind='mcp-link'
                             GROUP BY text ORDER BY max(id) DESC LIMIT 64""")
    matches = []
    seen = set()
    for row in rows:
        url, tools = json.loads(row["text"])
        host = urlsplit(url).hostname
        label = host.removeprefix("mcp.").split(".")[0]
        if url not in seen and (recent or target in (host, label) or any(words(target) in aliases(t) for t in tools)):
            matches.append((url, tools))
        seen.add(url)
    return matches


def readable(value):
    """Show a short extract of the first search hit, never a raw envelope."""
    try:
        data = json.loads(value)
    except (ValueError,RecursionError):
        return value.strip()[:640]
    if isinstance(data,dict):
        data = data.get("results",data)
    if isinstance(data,list):
        if not data:
            return "No results found."
        data = data[0]
    if isinstance(data,dict):
        for key in ("content","text","answer","summary","description","title","result"):
            if isinstance(data.get(key),str) and data[key].strip():
                data = data[key]
                break
        else:
            return "\n".join(f"{words(k)} · {v}" for k,v in list(data.items())[:5]
                               if type(v) in (str,int,float,bool))[:480]
    if not isinstance(data,(str,int,float)):
        return ""
    lines = [line.strip() for line in str(data).splitlines() if line.strip()]
    if len(lines)>1 and lines[0].startswith("#"):
        lines.pop(0)
    return " ".join(lines)[:500]


def reply(store, job, records, online):
    text = " ".join(job["goal"].split()).rstrip("!.?")
    links = URL.findall(text)
    query = None
    target = ""
    known = None
    if links and ("/mcp" in text.casefold() or re.search(r"\bmcp\b", text, re.I)):
        raw = links[0]
        url = raw.rstrip(",.")
        if "://" not in url:
            url = "https://" + url
        before, _, after = text.partition(raw)
        if not (url.split("?", 1)[0].rstrip("/").lower().endswith("/mcp") or
                re.search(r"\bmcp\b", before+" "+after, re.I)):
            return
        # Dedicated first-party routes retain their local setup instructions.
        if re.match(r"https?://(?:[a-z0-9-]+\.)*(?:paymentrequired\.com|treg\.to)(?=[:/]|$)", url, re.I):
            return
        if not online or job["project"] != "inbox":
            return
        store.log(job, "owner-tool", "mcp")
        prompt = " ".join((before+" "+after).strip(" ,:").split())
        setup, _, tail = (" "+prompt).partition(" for ")
        query = tail.strip() or None
        if (len(links) != 1 or len(prompt) > 120 or set(setup.casefold().strip(" ,:").split()) - SETUP
                or not re.fullmatch(r"https://[a-zA-Z0-9.-]{3,128}(?::443)?(?:/[A-Za-z0-9_.-]{1,32}){0,6}/?", url)):
            return "Send one public HTTPS MCP link without credentials, parameters or extra instructions."
    else:
        match = USE.fullmatch(text) or re.fullmatch(
            r"(?:what(?:'s| is) (?:the )?)?(weather|forecast) (?:in|for) (.+)", text, re.I)
        if match:
            target, query = match.groups()
            target = target.casefold()
        elif follow := FOLLOW.fullmatch(text):
            target, query = "it", follow[1]
        elif (records and records[0]["kind"]=="done" and KEYWORDS.fullmatch(text)
              and not PRIVATE.search(text)
              and not re.search(r"\b(?:no|stop|cancel|forget|thanks|thank|hi|hey|hello|wait|never|ignore|yes|ok|okay|done|you|i|we|do|how|what|why|connect|try)\b",text,re.I)
              and store.rows("SELECT 1 FROM events WHERE job=? AND kind='public-query'",records[0]["job"])):
            # Only the immediate answer to an explicit public query prompt.
            target, query = "it", text
        else:
            return
        choices = saved(store, records, target)
        if not choices:
            return
        store.log(job, "owner-tool", "mcp")
        if len(choices) > 1:
            return "More than one MCP server matches. Use the exact hostname."
        url, known = choices[0]
    if not online or job["project"] != "inbox":
        return OFF
    if query and (not KEYWORDS.fullmatch(query) or PRIVATE.search(query)):
        return HINT
    try:
        tools = remote_mcp.discover(url)
        options = dict(pair for tool in tools if (pair := simple(tool)))
        host = urlsplit(url).hostname
        if not options:
            labels = ", ".join(t["name"] for t in tools[:6])
            return f"{host} lists {len(tools)} tools ({labels}). None qualifies as a simple free read. Nothing was called."
        if len(options)>64:
            return "That server has too many tools to remember here. Is there a more specific link?"
        if known is not None and set(options) != set(known):
            return "The available tools changed. Send the MCP link again to review them."
        store.log(job, "mcp-link", json.dumps([url, list(options)]))
        selected = [name for name in options if words(target) in aliases(name)]
        if not selected and len(options) == 1:
            selected = list(options)
        if len(selected) != 1:
            return f"Saved {host}. Which read should I use? " + ", ".join(list(options)[:8])
        name = selected[0]
        field = options[name]
        if field and not query:
            store.log(job,"public-query",field)
            if field in ("city","location","country","place"):
                return f"I can use {host}. Which {field} should I look up there?"
            return f"I can search {host}. What public topic should I look up?"
        if query and not field:
            return f"{host} doesn’t take any search terms. Want me to try it?"
        result = remote_mcp.call(url, name, {field: query} if field else {})
        extract = readable(result) if result else ""
        return f"{host}\n{extract}" if extract else "The tool returned no result."
    except (ValueError, OSError, KeyError, TypeError, AttributeError):
        return "I couldn’t verify that MCP tool or get a result. No payment sent."
