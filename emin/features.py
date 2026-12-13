"""Local switches and capability descriptions. No note, task or wallet access."""
import http.client
import json
import os
from pathlib import Path

MENU = json.loads(Path(__file__).with_name("capabilities.json").read_text())


def enabled(store, name):
    try:
        cfg = json.loads((store.home / "config.json").read_text())
    except (OSError,ValueError):
        return False
    switches = cfg.get("features", {}) if isinstance(cfg,dict) else None
    return isinstance(switches, dict) and switches.get(name, True) is True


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
                if lang in MENU and key in MENU[lang]["answers"]:
                    return key, lang
        finally:
            conn.close()
    except (OSError, ValueError, TypeError, OverflowError, http.client.HTTPException):
        pass
    return "chat", "en"


def active_names(store, lang):
    from .offline import available
    return ", ".join(v for k,v in MENU[lang]["features"].items() if available(store,k))


def describe(store, job, topic, lang):
    """Render facts for this local chat, without interpreting the owner's words."""
    from .offline import available

    menu = MENU[lang]
    title, answer = menu["answers"][topic]
    if job["project"] == "voice":
        store.log(job, "voice-topic-de" if lang == "de" else "voice-topic", title)
    store.log(job, "capability", topic)
    if topic == "memory":
        notes, inbox = available(store, "memory"), available(store, "inbox")
        if not notes:
            return menu["tasks_only" if inbox else "notes_off"]
        if inbox:
            return menu["notes_tasks"]
    if topic == "install" and not enabled(store, "discovery"):
        return menu["links_off"]
    if "{tools}" in answer:
        names = active_names(store, lang)
        if not names:
            return menu["empty"]
        return answer.replace("{tools}", names)
    return answer
