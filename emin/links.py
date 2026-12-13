"""Match service links locally. Never fetch a pasted URL or load remote instructions."""
import json
import re
from pathlib import Path
from urllib.parse import urlsplit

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


def reply(store, job, cfg, records):
    words = [w.rstrip(",") for w in job["goal"].strip().rstrip("?!.,").split()]
    if not words or len(words)>40:
        return
    links = [w for w in words if w.lower().startswith(("https://","http://")) or LINK.fullmatch(w)]
    terms = {w.casefold().strip(",.?!") for w in words if w not in links}
    german = bool(terms & {"kannst","bitte","nutzen","installieren","verbinden","was","das","welche","du"})
    setup = terms & {"install","connect","add","enable","installieren","verbinden","einrichten"}
    # Keep directory reads narrow. Do not swallow a second request or a named product.
    if (not links and "tools" in terms and terms & {"you","du","available","list","welche"}
            and not terms - CHECK - setup - set("okay when have a list of and things that example search web internet websuche welche hast du und auch".split())):
        search = terms & {"web","internet","websuche"}
        if job["project"]=="voice":
            de = "Tools und Websuche" if search else "neue Tools" if setup else "meine Tools"
            en = "my tools and web search" if search else "adding new tools" if setup else "the tools i can use here"
            store.log(job,"voice-topic-de" if german else "voice-topic",de if german else en)
        if setup and not search:
            return ("noch nicht, schick mir den link und ich prüfe, was fehlt" if german else
                    "i can’t install one yet, send me the link and i’ll check what’s missing")
        return ("ich kann notizen speichern, dich erinnern und tool-links prüfen, die websuche ist aus" if german else
                "i can save notes by text, set reminders and check tool links, web search is off")
    if len(words)>16 or terms - setup - CHECK:
        return
    if links:
        if terms and not (setup or terms & {"use","tool","tools","mcp","nutzen","available","what","was"}):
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

    directory = json.loads(Path(__file__).with_name("services.json").read_text())
    card = directory.get((key or "").removesuffix("/mcp"))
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
        store.log(job,"voice-topic-de" if german else "voice-topic",("zugriff auf " if german else "access to the ")+card[0]+("-Tool" if german else " tool"))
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
    return (f"ich hab das {name} gefunden, aber es ist hier nicht verbunden" if german else
            f"i found the {name}, but it isn’t connected here")
