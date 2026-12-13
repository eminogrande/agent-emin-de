"""Local switches and capability descriptions. No note, task or wallet access."""
import http.client
import json
import os
from pathlib import Path

# These predictions need conversation context. None is a standalone action.
CONTEXT = {"name", "purpose", "retry"}
MENU = json.loads(Path(__file__).with_name("capabilities.json").read_text())


def permits(cfg, name, location="local"):
    """Select an allowed path. This never configures a destination or a wallet."""
    switches = cfg.get("features", {}) if isinstance(cfg, dict) else None
    if not isinstance(switches, dict) or location not in ("local", "hosted"):
        return False
    value = switches.get(name, True)
    if location == "hosted" and name not in ("memory", "reminders", "discovery"):
        return False
    return value is True or value in (location, "both")


def enabled(store, name, location="local"):
    try:
        cfg = json.loads((store.home / "config.json").read_text())
    except (OSError,ValueError):
        return False
    return permits(cfg, name, location)


def question_pair(text):
    """Reuse the Inbox boundary for short, paired questions without splitting URLs."""
    from scripts.inbox import parts
    from .links import LINK

    if not text.endswith("?") or len(text)>500 or LINK.search(text):
        return
    pieces = parts(text)
    if len(pieces)==2 and pieces[0] and pieces[1] and not pieces[0].endswith((".", "!", ";")):
        return pieces


def decision(job):
    """Ask the existing E5 process about a job by number. No text leaves the store."""
    port = os.getenv("EMIN_DECISION_PORT")
    if not port:
        return "chat", "en"
    try:
        host = f"127.0.0.1:{int(port)}"
        conn = http.client.HTTPConnection(host, timeout=.5)
        try:
            conn.request("POST", "/decision", json.dumps({"job":job["id"]}),
                         {"Content-Type":"application/json", "Origin":"http://"+host})
            response = conn.getresponse()
            if response.status == 200:
                key, lang = json.loads(response.read(128))
                if lang in MENU and isinstance(key,str) and (key in CONTEXT or key.removesuffix("+chat") in MENU[lang]["answers"]):
                    return key, lang
        finally:
            conn.close()
    except (OSError, ValueError, TypeError, OverflowError, http.client.HTTPException):
        pass
    return "chat", "en"


def active_names(store, lang, *, skip=None):
    from .offline import available
    return ", ".join(v for k,v in MENU[lang]["features"].items() if k != skip and available(store,k))


def clarify(store, job, records, topic, lang):
    """A suggested name is meaningful only in a pending tool conversation."""
    if len(records) < 2 or records[0]["kind"] != "done" or records[1]["job"] != records[0]["job"]:
        return
    last = records[0]["job"]
    previous = store.rows("SELECT text FROM events WHERE job=? AND kind='capability'", last)
    if not previous:
        return
    if topic == "name" and previous[0]["text"] in ("install", "tools"):
        return describe(store, job, topic, lang)
    # A repeated value answers the previous question. Never use it as a service ID.
    if previous[0]["text"] in ("name.en", "name.de"):
        value = job["goal"].strip().casefold()
        if value.isalnum() and value in records[1]["text"].casefold().split():
            return MENU[previous[0]["text"].split(".")[1]]["repeat"]


def describe(store, job, topic, lang, cfg=None):
    """Render facts for this local chat, without interpreting the owner's words."""
    from .offline import available

    menu = MENU[lang]
    paired = topic.endswith("+chat")
    label = topic.removesuffix("+chat")
    title, answer = menu["answers"][label]
    if job["project"] == "voice":
        store.log(job, "voice-topic-de" if lang == "de" else "voice-topic", title)
    store.log(job, "capability", f"name.{lang}" if topic == "name" else topic)
    if label in ("setup", "wallet", "audio"):
        if not enabled(store, "status"):
            return menu["status_off"]
        from .profile import snapshot
        info = snapshot(store, cfg)
        if label == "setup":
            return answer.format(model=info["model"] or menu["local_model"])
        if label == "wallet":
            return menu["paired"] if info["wallet_file"] else answer
        return menu["audio_" + info["audio"]]
    if label == "memory":
        notes, inbox = available(store, "memory"), available(store, "inbox")
        if not notes:
            return menu["tasks_only" if inbox else "notes_off"]
        if inbox:
            return menu["notes_tasks" if available(store, "voice") else "notes_tasks_text"]
    if label == "install":
        names = active_names(store, lang, skip="discovery")
        limit = answer if enabled(store, "discovery") else menu["links_off"]
        if names and not paired:
            return menu["local"].format(tools=names) + "\n" + limit
        return limit
    if "{tools}" in answer:
        names = active_names(store, lang)
        if not names:
            return menu["empty"]
        return answer.replace("{tools}", names)
    return answer
