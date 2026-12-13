"""Match service links locally. Never fetch a pasted URL or load remote instructions."""
import json
import re
from pathlib import Path
from urllib.parse import urlsplit

DIRECTORY = json.loads(Path(__file__).with_name("services.json").read_text())
# Only the first-party servers checked by scripts/check-services.py --inventory.
MCP = {f"{service}.paymentrequired.com" for service in
       "wallet banking iban calls router remit mail inbox vault buybitcoin tools".split()}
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


def public_root(key):
    root = key.removesuffix("/mcp")
    return root if root in MCP else key


def public_key(value):
    """Only an exact public name or endpoint. A URL never falls back to a substring."""
    key = endpoint(value)
    if key:
        return public_root(key)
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
    retry = topic == "retry"
    purpose = topic == "purpose"
    about_service = topic in ("tools", "install", "retry", "purpose")

    def clarify():
        # Only the pending conversation can answer this with a short service name.
        store.log(job, "capability", "name.de" if german else "name.en")
        return "welches tool meinst du?" if german else "which tool do you mean?"

    if not links:
        choices = []
        phrase = " " + " ".join(w.casefold().strip(",.?!") for w in words) + " "
        for key, card in DIRECTORY.items():
            name = card[0].casefold()
            if " " + name + " " not in phrase:
                continue
            # "tools" is both the hub name and a generic plural.
            if name in CHECK and not any(f" {name} {noun} " in phrase for noun in ("tool","service")):
                continue
            rest = terms - set(name.split())
            # An explicit service name in a short directory question also
            # works when the classifier abstains or is unavailable.
            explicit = rest & {"tool","service","mcp"} and not (rest - CHECK - setup - {"service","with","work"})
            if explicit or (about_service and rest):
                known.append(key)
            elif terms & {"or","oder"} and terms & {"tool","tools","service","mcp"}:
                choices.append(key)
        # E5 can pick Wallet or ordinary chat before it sees a choice.
        # Only clarify when exact service names account for the remaining words.
        if len(choices)>1:
            names = {word for key in choices for word in DIRECTORY[key][0].casefold().split()}
            if not (terms - names - CHECK - setup - {"or","oder","service"}):
                known = choices
    if not known and not links and records and records[0]["kind"]=="done":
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
        if not (retry or purpose or known or (links and about_service)):
            return
        german = german or lang == "de"
    if known:
        if len(known)>1:
            return clarify()
        key = known[0]
    elif links:
        if terms and not (about_service or setup or terms & {"use","tool","tools","mcp","nutzen","available","what","was"}):
            return
        if len(links)>1:
            return clarify()
        key = endpoint(links[0])
    else:
        if not (retry or purpose) and (not terms & {"it","tool","das","es"} or not (
                setup or terms & {"use","nutzen","what","was"})):
            return
        previous = records and records[0]
        match = previous and previous["kind"]=="done" and store.rows(
            "SELECT text FROM events WHERE job=? AND kind='tool-link'",previous["job"])
        if not match:
            if "tool" in terms and setup:
                return "schick mir bitte den link" if german else "which tool? send me the link"
            return
        key = match[0]["text"]

    card = DIRECTORY.get(public_root(key or ""))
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
        name = card[0]
        if purpose:
            summary = f"wofür {name} da ist" if german else f"what {name} does"
        elif retry:
            summary = f"ob ich {name} testen kann" if german else f"whether i can test {name}"
        else:
            summary = f"ob ich das {name}-Tool nutzen kann" if german else f"whether i can use the {name} tool"
        store.log(job,"voice-topic-de" if german else "voice-topic",summary)
    if card and (purpose or (terms & {"what","was"} and not setup and not retry)):
        return "damit kannst du "+card[2] if german else "it lets you "+card[1]
    if configured:
        return ("das tool ist eingerichtet, aber in diesem chat deaktiviert" if german else
                "it’s configured, but this chat has tools turned off")
    if retry:
        if german:
            return f"ich kann {card[0]} hier nicht testen, der Dienst ist nicht verbunden"
        return f"i can’t test {card[0]} here, it isn’t connected"
    if setup and not links and not known:
        if len(card)>3:
            return card[4 if german else 3]
        return "ich kann hier keine tools verbinden" if german else "i can’t connect tools from this chat"
    name = card[0]+"-Tool" if german else card[0]+" tool"
    status = (f"ich hab das {name} gefunden, aber es ist hier nicht verbunden" if german else
              f"i found the {name}, but it isn’t connected here")
    if len(card)>3:
        return status + "\n" + card[4 if german else 3]
    return status
