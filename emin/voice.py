"""Optional local voice notes. No API key goes to a subprocess or a model."""
import base64
import hashlib
import json
import os
import re
import subprocess
import tempfile
import time
import urllib.request
from pathlib import Path

from .pay import Direct

LIMIT = 4 * 1024 * 1024


def style(home):
    source = home / "VOICE.md"
    default = Path(__file__).with_name("VOICE.md")
    defaults = default.read_text().splitlines()
    try:
        lines = source.read_text().splitlines()
    except (OSError,UnicodeError):
        lines = defaults
    frames = dict(line.split(" = ",1) for line in defaults + lines if " = " in line and "{topic}" in line)
    return "\n".join(line for line in lines if "{topic}" not in line).strip(), frames


def preview(home, row):
    from .whatsapp import casual
    language = "de" if row["kind"].endswith("-de") else "en"
    topic = casual(row["text"].strip()).rstrip(".?!")
    return style(home)[1][language].replace("{topic}",topic)


def quick_reply(store, job, question, records):
    """Use known bridge limits and recent topics without asking a model to guess."""
    if re.fullmatch(r"can you (?:see|access|read) (?:all )?my (?:open tasks|memory|saved notes)"
                    r"(?: (?:or|and|that|from|in) [^?!.]{1,110})?",question):
        store.log(job,"voice-topic","access to your tasks and notes")
        return "i can see our recent chat, for tasks or saved notes i need a text message"
    if re.fullmatch(r"kannst du meine (?:offenen aufgaben|gespeicherten notizen|erinnerungen)"
                    r"(?: (?:lesen|sehen|abrufen|anzeigen))?",question):
        store.log(job,"voice-topic-de","zugriff auf deine aufgaben und notizen")
        return "hier nur unseren letzten chat, für aufgaben oder notizen schreib mir bitte kurz"

    german = question in ("worum ging es","worüber haben wir gesprochen")
    if not german and not re.fullmatch(
            r"(?:ok(?:ay)?,? )?(?:(?:can|could) you )?(?:give me a list of )?"
            r"(?:(?:recap |summari[sz]e )?(?:everything (?:that )?|what )we (?:talked about|discussed|did)"
            r"|what did we (?:talk about|discuss|do))(?: in this chat| today)?",question):
        return
    # Use only completed turns from the current WhatsApp history, never a previous recap.
    topics = []
    for row in reversed(records):
        if row["kind"]!="done":
            continue
        found = store.rows("SELECT text FROM events WHERE job=? AND kind IN ('voice-topic','voice-topic-de') ORDER BY id DESC LIMIT 1",
                           row["job"])
        if not found:
            return
        if found[0]["text"] not in topics:
            topics.append(found[0]["text"])
    if topics:
        store.log(job,"voice-recap-de" if german else "voice-recap","unseren letzten chat" if german else "a recap of our chat")
        return ("es ging um " if german else "we talked about ")+(" und " if german else " and ").join(topics)


def download(key, media, metadata):
    ident = media["id"]
    if not isinstance(ident, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,100}", ident):
        raise ValueError("Invalid media id")
    info = metadata(key, "/media/" + ident)
    expected = "https://lookaside.fbsbx.com/agent/v1/media/" + ident + "/content"
    # Meta signs the query. Keep it byte-for-byte, never relax the origin or path.
    url = info["url"]
    if (not isinstance(url, str) or url.partition("?")[0] != expected or "#" in url
            or not re.fullmatch(r"[!-~]+", url)
            or info["id"] != ident or not info["mime_type"].startswith("audio/")
            or not 0 < info["file_size"] <= LIMIT):
        raise ValueError("Unexpected media")
    client = urllib.request.build_opener(urllib.request.ProxyHandler({}), Direct)
    req = urllib.request.Request(url, headers={"Authorization": "Bearer " + key})
    with client.open(req, timeout=15) as r:
        raw = r.read(LIMIT + 1)
    digest = hashlib.sha256(raw)
    if (len(raw) != info["file_size"] or digest.hexdigest() != info["sha256"].lower()
            or digest.digest() != base64.b64decode(media["sha256"], validate=True)):
        raise ValueError("Media mismatch")
    return raw


def liquid(url, wav, language='auto'):
    prompt = {'auto':'Perform ASR.', 'de':'Perform ASR in German.', 'en':'Perform ASR in English.'}[language]
    from .diagnostics import endpoint
    audio = base64.b64encode(wav).decode()
    body = {"model":"local","messages":[{"role":"system","content":prompt},
            {"role":"user","content":[{"type":"input_audio","input_audio":{"format":"wav","data":audio}}]}],
            "temperature":0,"stream":False,"max_tokens":512}
    req = urllib.request.Request(endpoint(url), json.dumps(body).encode(), {"Content-Type":"application/json"})
    client = urllib.request.build_opener(urllib.request.ProxyHandler({}), Direct)
    with client.open(req, timeout=90) as r:
        choice = json.loads(r.read(65536))["choices"][0]
    if choice.get("finish_reason")!="stop" or choice["message"].get("tool_calls"):
        raise ValueError("Incomplete transcript")
    return choice["message"]["content"].strip()


class LongNote(ValueError):
    pass


def transcribe(home, raw):
    model = home / "voice/ggml-tiny.bin"
    with tempfile.TemporaryDirectory() as folder:
        def run(*cmd):
            subprocess.run(cmd, input=raw if cmd[0]=="ffmpeg" else b"", check=True,
                           env={"PATH":os.environ.get("PATH", os.defpath)}, cwd=folder,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=90)
        run("ffmpeg","-nostdin","-protocol_whitelist","pipe","-i","pipe:0","-vn","-t","61",
            "-ar","16000","-ac","1","-c:a","pcm_s16le","note.wav")
        if (Path(folder)/"note.wav").stat().st_size > 60*32000 + 128:
            raise LongNote("Keep notes under one minute")
        cfg = json.loads((home/"config.json").read_text())
        url = cfg.get("voice_url")
        language = cfg.get("voice_language","auto")
        if language not in ("en","de","auto"):
            raise ValueError("Set voice_language to en, de or auto")
        if url:
            text = liquid(url,(Path(folder)/"note.wav").read_bytes(),language)
        else:
            run(str(home/"voice/whisper-cli"),"-m",str(model),"-f","note.wav","-t","2",
                "-l",language,"-nt","-otxt","-of","note")
            text = (Path(folder)/"note.txt").read_text().strip()
        if not text or len(text)>3500:
            raise ValueError("No short transcript")
        return text


def process(s, key, metadata, row):
    # A recognized sentence is chat text, never a slash command or tool request.
    try:
        transcript = transcribe(s.home, download(key, json.loads(row["media"]), metadata))
        local = json.loads((s.home/"config.json").read_text()).get("cea_model") == "local"
        reply = None if local else "Did I hear this right?\n" + transcript
    except LongNote:
        reply = "That was over a minute. Could you split it into shorter notes?"
    except Exception:
        reply = "I couldn’t hear that clearly. Could you send it again?"
    with s.db(True) as db:
        if not db.execute("DELETE FROM wa_voice WHERE id=? AND owner=(SELECT owner FROM wa)",
                          (row["id"],)).rowcount:
            return
        if reply:
            db.execute("INSERT INTO outgoing(text,state) VALUES(?,'queued')", (reply,))
        else:
            s.submit("voice", transcript, "chat", origin="wa:" + row["id"], tx=db)


def worker(s, key, metadata):
    while True:
        try:
            rows = s.rows("SELECT * FROM wa_voice WHERE owner=(SELECT owner FROM wa) ORDER BY rowid LIMIT 1")
            if rows:
                process(s, key, metadata, rows[0])
            else:
                time.sleep(1)
        except Exception:
            time.sleep(5)
