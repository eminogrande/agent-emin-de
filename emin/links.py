"""Match service links locally. Never fetch a pasted URL or load remote instructions."""
import json
import re
from pathlib import Path
from urllib.parse import urlsplit

DIRECTORY = json.loads(Path(__file__).with_name("services.json").read_text())
LINK = re.compile(r"(?:https?://)?(?:[a-z0-9-]+\.)+[a-z]{2,}(?::\d+)?(?:[/?#]\S*)?",re.I|re.ASCII)
# Keep mixed requests in chat. This vocabulary can only select a directory read.
CHECK = set(("can could you i we which use it this that what do does the tool tools mcp available "
             "please is here for me kann kannst du das nutzen es was bitte ist").split())


def endpoint(value):
    if not isinstance(value,str) or not LINK.fullmatch(value):
        return
    url = urlsplit(value if "://" in value else "https://"+value)
    if (url.scheme=="https" and url.netloc.lower()==url.hostname
            and not url.query and not url.fragment):
        return url.hostname+url.path.rstrip("/")


def public_key(value):
    """Only an exact public name or endpoint. A URL never falls back to a substring."""
    key = endpoint(value)
    if key:
        return key.removesuffix("/mcp")
    names = [host for host, card in DIRECTORY.items() if card[0].casefold() == value.casefold()]
    return names[0] if len(names) == 1 else None


def lookup(value):
    """Small read-only contract for other agents. Never include owner configuration."""
    card = DIRECTORY.get(public_key(value.strip()))
    if not card:
        return {"found":False, "next":"Ask for the service link."}
    return {"found":True, "name":card[0], "purpose":card[1], "callable":False,
            "next":card[3] if len(card)>3 else "Explain what it does. This is a directory entry only."}


def reply(store, job, cfg, records, topic="chat", lang="en"):
    words = [w.rstrip(",") for w in job["goal"].strip().rstrip("?!.,").split()]
    if not words or len(words)>40:
        return
    links = [w for w in words if w.lower().startswith(("https://","http://")) or LINK.fullmatch(w)]
    terms = {w.casefold().strip(",.?!") for w in words if w not in links}
    german = bool(terms & {"kannst","bitte","nutzen","installieren","verbinden","was","das","welche","du"})
    setup = terms & {"install","connect","add","enable","installieren","verbinden","einrichten"}
    # A capability prediction may resolve a single exact catalog name. Do not
    # turn an unknown word into a tool, or rescue an invalid link by its label.
    known = []
    if not links and topic in ("tools", "install"):
        known = [key for key, card in DIRECTORY.items() if card[0].casefold() in terms - CHECK]
    elif not links and records and records[0]["kind"]=="done":
        # The entire reply may be a service name after a request to clarify.
        key = public_key(" ".join(words))
        if key in DIRECTORY:
            previous = store.rows("SELECT text FROM events WHERE job=? AND kind='capability'", records[0]["job"])
            if previous and previous[0]["text"] in ("name.en", "name.de", "tools", "install"):
                known = [key]
                if previous[0]["text"].startswith("name."):
                    lang = previous[0]["text"].split(".")[1]
    # A recognized service link is metadata. It never becomes a callable endpoint.
    if len(words)>16 or terms - setup - CHECK:
        if not known and (not links or topic not in ("tools", "install")):
            return
        german = lang == "de"
    if known:
        if len(known)>1:
            return "welches tool meinst du?" if german else "which tool do you mean?"
        key = known[0]
    elif links:
        if terms and not (topic in ("tools", "install") or setup or terms & {"use","tool","tools","mcp","nutzen","available","what","was"}):
            return
        if len(links)>1:
            return "welches tool meinst du?" if german else "which tool do you mean?"
        key = endpoint(links[0])
    else:
        if not terms & {"it","tool","das","es"} or not (
                setup or terms & {"use","nutzen","what","was"}):
            return
        previous = records and records[0]
        match = previous and previous["kind"]=="done" and store.rows(
            "SELECT text FROM events WHERE job=? AND kind='tool-link'",previous["job"])
        if not match:
            if "tool" in terms and setup:
                return "schick mir bitte den link" if german else "which tool? send me the link"
            return
        key = match[0]["text"]

    card = DIRECTORY.get((key or "").removesuffix("/mcp"))
    registered = {endpoint(t.get("url")) for t in cfg["tools"].values() if isinstance(t,dict)}
    hub = endpoint(cfg.get("hub"))
    registered.add(hub)
    configured = key and (key in registered or key+"/mcp" in registered or
                          key.removesuffix("/mcp")==hub)
    if not card and not configured:
        store.log(job,"tool-link","")  # Never reuse an older match for a new, unknown link.
        return "ich finde dafür kein passendes tool" if german else "i couldn’t match that link to a tool here"
    store.log(job,"tool-link",key)
    if job["project"]=="voice" and card:
        store.log(job,"voice-topic-de" if german else "voice-topic",("ob ich das " if german else "whether i can use the ")+card[0]+("-Tool nutzen kann" if german else " tool"))
    if card and terms & {"what","was"} and not setup:
        return "damit kannst du "+card[2] if german else "it lets you "+card[1]
    if configured:
        return ("das tool ist eingerichtet, aber in diesem chat deaktiviert" if german else
                "it’s configured, but this chat has tools turned off")
    if setup:
        if len(card)>3:
            return card[4 if german else 3]
        return "ich kann hier keine tools verbinden" if german else "i can’t connect tools from this chat"
    name = card[0]+"-Tool" if german else card[0]+" tool"
    status = (f"ich hab das {name} gefunden, aber es ist hier nicht verbunden" if german else
              f"i found the {name}, but it isn’t connected here")
    if len(card)>3:
        return status + "\n" + card[4 if german else 3]
    return status
