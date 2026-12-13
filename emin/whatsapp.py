"""Personal WhatsApp Agent Platform v1. Private owner chat and optional offline transcripts."""
import fcntl
import json
import os
import re
import textwrap
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone

from . import checkins, metrics
from .features import enabled as active
from .pay import Direct
from .runtime import command
from .store import event
from .upstream import following

API = "https://api.whatsapp.com/agent/v1"


def save_key(s, key):
    if not key or not key.isascii() or any(c.isspace() for c in key):
        raise ValueError("Invalid key")
    tmp = s.home / "whatsapp.key.new"
    with open(tmp, "x", opener=lambda p, f: os.open(p, f, 0o600)) as out:
        out.write(key)
    tmp.replace(s.home / "whatsapp.key")


def request(key, path, body=None):
    client = urllib.request.build_opener(urllib.request.ProxyHandler({}), Direct)
    req = urllib.request.Request(API + path, json.dumps(body).encode() if body else None,
                                 {"Authorization": "Bearer " + key, "Content-Type": "application/json"})
    with client.open(req, timeout=60) as r:
        return None if r.status == 204 else json.load(r)


def init(s):
    with s.db(True) as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS wa(id INTEGER PRIMARY KEY, owner TEXT, cursor INTEGER);
        INSERT OR IGNORE INTO wa(id) VALUES(1);
        CREATE TABLE IF NOT EXISTS wa_options(id INTEGER PRIMARY KEY, stats INTEGER);
        INSERT OR IGNORE INTO wa_options VALUES(1,0);
        CREATE TABLE IF NOT EXISTS wa_more(event INTEGER PRIMARY KEY, position INTEGER);
        CREATE TABLE IF NOT EXISTS inbound(id TEXT PRIMARY KEY);
        CREATE TABLE IF NOT EXISTS outgoing(id INTEGER PRIMARY KEY, event INTEGER UNIQUE, text TEXT, state TEXT);
        CREATE TABLE IF NOT EXISTS wa_voice(id TEXT PRIMARY KEY,owner TEXT,media TEXT);
        CREATE TABLE IF NOT EXISTS wa_reminders(
            id INTEGER PRIMARY KEY, owner TEXT, schedule TEXT, remaining INTEGER, text TEXT,
            due REAL, pending INTEGER UNIQUE);
        CREATE INDEX IF NOT EXISTS wa_due ON wa_reminders(due) WHERE remaining>0;
        """)

        if not any(col["name"]=="chat_job" for col in db.execute("PRAGMA table_info(outgoing)")):
            db.execute("ALTER TABLE outgoing ADD COLUMN chat_job INTEGER")
        checkins.setup(db)

def next_due(schedule):
    return following(schedule, datetime.fromtimestamp(time.time(), timezone.utc)).timestamp()


def reminder(db, owner, body):
    cancel = re.fullmatch(r"/remind\s+cancel\s+([1-9][0-9]{0,17})", body)
    if cancel:
        args = (cancel[1], owner)
        if not db.execute("UPDATE wa_reminders SET due=NULL WHERE id=? AND owner=? AND due IS NOT NULL",
                          args).rowcount:
            return "No such reminder"
        db.execute("""UPDATE outgoing SET state='cancelled' WHERE state='queued' AND id IN
                      (SELECT pending FROM wa_reminders WHERE id=? AND owner=?)""", args)
        return f"Cancelled reminder #{cancel[1]}"

    match = re.fullmatch(r"/remind\s+([1-9][0-9]?[mhd])\s+([1-9][0-9]?)\s+(\S.{0,999})", body, re.S)
    if not match or int(match[2]) > 30:
        return "Usage: /remind 1h 3 Call Sam (1–99 m/h/d, 1–30 sends, 1–1000 characters) or /remind cancel ID"
    schedule = "every " + match[1]
    rid = db.execute("INSERT INTO wa_reminders(owner,schedule,remaining,text,due) VALUES(?,?,?,?,?)",
                     (owner, schedule, int(match[2]), match[3], next_due(schedule))).lastrowid
    if os.getenv("EMIN_ASSISTANT")=="1" and match[2]=="1":
        reply = f"i’ll remind you in {match[1]} about {match[3][:120]}"
        if db.execute("SELECT stats FROM wa_options WHERE id=1").fetchone()[0]:
            reply += f"\n/remind cancel {rid}"
        return reply
    return f"Reminder #{rid}: {match[2]} sends {schedule}. Stop: /remind cancel {rid}"


def owner_read(s, db, body, mid):
    """Handle one direct owner question. Never interpret a transcript as a command."""
    question = " ".join(body.split()).rstrip(".?!")
    question = re.sub(r"^(?:(?:can|could) you )?(?:please )?| please$", "", question, flags=re.I)
    phrase = question.casefold().replace("’", "'")
    show_tasks = re.fullmatch(r"(?:show|list)(?: me)? my (?:(?:open |pending )?tasks|inbox)", phrase)
    if show_tasks or phrase in ("what's in my inbox", "what is in my inbox",
                  "what tasks do i have left", "what's still on my list",
                  "what's on my list", "what's on my to-do list", "what's still open",
                  "what other unfinished business do we have", "what unfinished business do we have",
                  "zeig meinen posteingang", "zeig mir meinen posteingang", "zeig mir meine aufgaben",
                  "was ist noch offen", "was muss ich noch erledigen"):
        reply = inbox_summary(db) if active(s, "inbox") else "your inbox is off here"
    elif phrase in ("show my reminders", "show me my reminders", "list my reminders", "list me my reminders",
                    "what reminders do i have",
                    "what are my reminders", "welche erinnerungen habe ich", "zeig mir meine erinnerungen"):
        if not active(s, "reminders"):
            reply = "reminders are off here"
        else:
            rows = db.execute("""SELECT text FROM wa_reminders WHERE owner=(SELECT owner FROM wa)
                AND due IS NOT NULL AND remaining>0 ORDER BY due LIMIT 9""").fetchall()
            reply = "no upcoming reminders"
            if rows:
                reply = "next 8 reminders" if len(rows)>8 else "upcoming reminders"
                reply += "".join("\n- " + row[0][:300] for row in rows[:8])
    else:
        # Match the request without casefolding the literal search term (Straße != strasse).
        subject = r"([\w-]+(?:['’]\w+)?(?: [\w-]+){0,5})"
        match = (re.fullmatch(r"(?:what did i save|what have i saved|what do my notes say) about (?:my )?" + subject, question, re.I)
                 or re.fullmatch(r"(?:recall|erinnere dich): " + subject, question, re.I)
                 or re.fullmatch(r"was habe ich (?:zu|über) (?:mein(?:e|en|em)? )?" + subject + r" gespeichert", question, re.I))
        if not match:
            return False
        term = match[1]
        words = set(term.casefold().split())
        if not active(s, "memory"):
            reply = "saved notes are off here"
        elif (not any(c.isalnum() for c in term) or words & {"and", "or", "und", "oder"}
              or words <= {"it", "that", "this", "them", "these", "those", "a", "an", "the", "my", "me",
                           "das", "es", "dies", "der", "die", "den", "dem", "ein", "eine",
                           "mein", "meine", "meinen", "meinem", "meiner"}):
            reply = "which word should i look for in your notes?"
        elif len(term.encode()) > 240:
            reply = "Please give me one short line."
        else:
            s.submit("recall", term, "chat", "wa:" + mid, tx=db)
            return True
    # A direct list has no chat job. Order it against resets without logging its contents.
    event(db, None, "owner-read", "")
    db.execute("INSERT INTO outgoing(event,text,state) VALUES(last_insert_rowid(),?,'queued')", (reply,))
    return True


def ingest(s, page, voice=False):
    voice = voice and active(s,"voice")
    offset = page["next_offset"]
    if type(offset) is not int:
        raise ValueError("Invalid offset")
    for entry in page["entry"]:
        for change in entry["changes"]:
            if change["field"] != "messages":
                continue
            for m in change["value"].get("messages", []):
                if isinstance(m,dict) and m.get("type")=="image":
                    # Never fetch media, claim the owner, or parse a caption as a command.
                    with s.db(True) as db:
                        owner = db.execute("SELECT owner FROM wa").fetchone()[0]
                        mid = m.get("id")
                        if (not owner or owner != m.get("from") or not isinstance(mid,str) or not mid.strip()
                                or not db.execute("INSERT OR IGNORE INTO inbound VALUES(?)",(mid,)).rowcount):
                            continue
                        checkins.activity(db,owner)
                        image = m.get("image")
                        caption = image.get("caption") if isinstance(image,dict) else None
                        if (os.getenv("EMIN_ASSISTANT")=="1" and isinstance(caption,str)
                                and caption.strip() and len(caption)<=1024):
                            s.submit("caption",caption,"chat","wa:"+mid,tx=db)
                        else:
                            db.execute("INSERT INTO outgoing(text,state) VALUES(?,'queued')",
                                       ("I can’t see the photo yet. Can you describe it?",))
                    continue
                if voice and isinstance(m,dict) and m.get("type")=="audio":
                    audio = m.get("audio")
                    if (isinstance(audio,dict) and audio.get("voice") is True
                            and isinstance(m.get("from"),str) and isinstance(m.get("id"),str) and m["id"]):
                        with s.db(True) as db:
                            if (m["from"] == db.execute("SELECT owner FROM wa").fetchone()[0]
                                    and db.execute("INSERT OR IGNORE INTO inbound VALUES(?)",(m["id"],)).rowcount):
                                checkins.activity(db,m["from"],s,m["id"])
                                db.execute("INSERT INTO wa_voice VALUES(?,?,?)",
                                           (m["id"],m["from"],json.dumps(audio)))
                    continue
                if not isinstance(m, dict) or m.get("type") != "text" or not isinstance(m.get("text"), dict):
                    continue
                body = m["text"].get("body")
                if (not isinstance(m.get("from"), str) or not re.fullmatch(r"user:[^\s]+", m["from"])
                        or not isinstance(m.get("id"), str) or not m["id"].strip()
                        or not isinstance(body, str) or not body.strip()):
                    continue
                with s.db(True) as db:
                    db.execute("UPDATE wa SET owner=? WHERE owner IS NULL", (m["from"],))
                    if db.execute("SELECT owner FROM wa").fetchone()[0] != m["from"]:
                        continue
                    if not db.execute("INSERT OR IGNORE INTO inbound VALUES(?)", (m["id"],)).rowcount:
                        continue
                    checkins.activity(db,m["from"],s,m["id"])
                    # Only accept text and the explicit control commands. Never run a shell.
                    try:
                        phrase = body.strip().casefold().rstrip(".?!")
                        if os.getenv("EMIN_ASSISTANT")=="1":
                            reply = checkins.control(db,m["from"],body.strip())
                            if reply:
                                db.execute("INSERT INTO outgoing(text,state) VALUES(?,'queued')",(reply,))
                                continue
                            if phrase in ("start a new chat","neuer chat"):
                                body = "/new"
                            elif phrase in ("show voice previews","hide voice previews","sprachnotizen anzeigen","sprachnotizen ausblenden"):
                                enabled = phrase in ("show voice previews","sprachnotizen anzeigen")
                                db.execute("INSERT OR REPLACE INTO ticks VALUES('wa-preview',?)",(int(enabled),))
                                db.execute("INSERT INTO outgoing(text,state) VALUES(?,'queued')",
                                           ("i’ll show what i heard" if enabled else "i’ll just send the answer",))
                                continue
                            elif dated_note := re.fullmatch(r"(diary|tomorrow|tagebuch|morgen):\s+(.+)",body.strip(),re.I):
                                note = checkins.dated(db,m["from"],dated_note[1],dated_note[2])
                                if not note:
                                    db.execute("INSERT INTO outgoing(text,state) VALUES(?,'queued')",
                                               ("which time zone should i use before saving that?",))
                                    continue
                                body = "/remember "+note
                            elif note := re.fullmatch(r"(?:remember this|merk dir):\s*(.+)", body.strip(), re.I):
                                body = "/remember " + note[1]
                            elif note := re.fullmatch(r"(?:remember this|merk dir),? +([^?\r\n]+)", body.strip(), re.I):
                                body = "/remember " + note[1]
                            elif note := re.fullmatch(r"(?:recall|erinnere dich):\s*(.+)", body.strip(), re.I):
                                body = "/recall " + note[1]
                            elif owner_read(s, db, body, m["id"]):
                                continue
                        if body.split(maxsplit=1)[0] == "/remind":
                            if active(s,"reminders") or body.split()[1:2] == ["cancel"]:
                                reply = reminder(db, m["from"], body.strip())
                            else:
                                reply = "reminders are off here"
                        elif body.strip() in ("/stats on", "/stats off"):
                            enabled = body.strip() == "/stats on"
                            db.execute("UPDATE wa_options SET stats=? WHERE id=1",(int(enabled),))
                            reply = "I’ll show the numbers." if enabled else "Back to plain replies."
                        elif body.strip().split()[0] == "/feedback":
                            note = body.strip()[len("/feedback"):].strip()
                            last = db.execute("""SELECT e.job FROM outgoing o JOIN events e ON e.id=o.event
                                JOIN jobs j ON j.id=e.job WHERE o.state='sent' AND j.kind='chat'
                                AND e.id>coalesce((SELECT max(id) FROM events WHERE kind='new-chat'),0)
                                ORDER BY o.id DESC LIMIT 1""").fetchone()
                            if not last:
                                reply = "There’s no chat reply to review yet."
                            elif not 1 <= len(note) <= 500:
                                reply = "Add a short note after /feedback."
                            else:
                                event(db,last[0],"feedback",note)
                                reply = "I’ve saved your feedback."
                        elif body.strip().split()[0] in ("/remember", "/recall") and os.getenv("EMIN_ASSISTANT")=="1":
                            action, _, content = body.strip().partition(" ")
                            if not active(s,"memory"):
                                reply = "saved notes are off here"
                            elif not content.strip() or len(content.encode())>240 or "\n" in content:
                                reply = "Please give me one short line."
                            else:
                                s.submit(action[1:],content,"chat","wa:"+m["id"],tx=db)
                                continue
                        elif (os.getenv("EMIN_ASSISTANT")=="1" and
                              (draft := re.fullmatch(r"(?:draft a blog post:|blogentwurf:|/draft)\s+(.+)",body.strip(),re.I|re.S))):
                            if active(s,"drafts"):
                                s.submit("blog",draft[1],"local","wa:"+m["id"],tx=db)
                                continue
                            reply = "drafts are off here"
                        elif phrase in (
                                "/full","show me the full text","give me the whole text","show me the full draft",
                                "zeig mir den ganzen text","zeig mir den ganzen entwurf"):
                            draft_only = phrase.endswith(("draft","entwurf"))
                            last = db.execute("""SELECT e.id,e.text,e.job FROM events e JOIN jobs j ON j.id=e.job
                                JOIN outgoing o ON o.event=e.id WHERE o.state='sent' AND e.kind='done'
                                AND (?=0 OR j.id=(SELECT max(id) FROM jobs WHERE kind='local'
                                    AND project='blog' AND origin LIKE 'wa:%'))
                                AND j.id>coalesce((SELECT CAST(text AS INTEGER) FROM events
                                    WHERE kind='new-chat' ORDER BY id DESC LIMIT 1),0)
                                ORDER BY o.id DESC LIMIT 1""",(int(draft_only),)).fetchone()
                            if last:
                                db.execute("DELETE FROM wa_more WHERE event=?",(last["id"],))
                                for start in range(0,len(last["text"]),4000):
                                    chunk = last["text"][start:start+4000]
                                    db.execute("INSERT INTO outgoing(text,state,chat_job) VALUES(?,'queued',?)",
                                               (chunk,last["job"]))
                                continue
                            reply = "I don’t have a finished draft here." if draft_only else "There’s no previous answer here."
                        elif phrase in ("/more","more","weiter"):
                            last = db.execute("""SELECT e.id,e.text,e.job,m.position,j.kind FROM wa_more m
                                JOIN events e ON e.id=m.event JOIN jobs j ON j.id=e.job JOIN outgoing o ON o.event=e.id
                                WHERE o.state='sent' ORDER BY e.id DESC LIMIT 1""").fetchone()
                            if last:
                                for part in chat_page(db,last["id"],last["text"],last["position"],
                                        informal=last["kind"]=="chat" and os.getenv("EMIN_ASSISTANT")=="1"):
                                    db.execute("INSERT INTO outgoing(text,state,chat_job) VALUES(?,'queued',?)",
                                               (part,last["job"]))
                                continue
                            reply = "That’s everything I have."
                        elif body.strip() == "/inbox":
                            owner_read(s, db, "show my inbox", m["id"])
                            continue
                        else:
                            result = command(s, body, "wa:" + m["id"], tx=db)
                            if isinstance(result, dict) and result.get("state") == "received":
                                continue  # Wait for the actual reply.
                            if body.strip() == "/new":
                                db.execute("DELETE FROM wa_more")
                                db.execute("DELETE FROM wa_voice")
                            reply = command_reply(result)
                            if body.strip()=="/new" and os.getenv("EMIN_ASSISTANT")=="1":
                                reply = "fresh chat, your notes and tasks are still here"
                    except (OverflowError, KeyError, ValueError):
                        reply = "I couldn't follow that command. Could you check it?"
                    db.execute("INSERT INTO outgoing(text,state) VALUES(?,'queued')", (reply[:4096],))
    with s.db(True) as db:
        db.execute("UPDATE wa SET cursor=?", (offset,))


def inbox_summary(db):
    if db.execute("SELECT count(*) FROM sqlite_master WHERE name IN ('suggestions','feedback')").fetchone()[0] == 2:
        items = db.execute("""SELECT s.text, s.revision>0 AND f.text IS NOT NULL AS reviewed
            FROM suggestions s LEFT JOIN feedback f USING(text,kind,priority)
            WHERE s.kind='task' AND s.archived=0
            ORDER BY reviewed DESC, CASE s.priority WHEN 'now' THEN 1 WHEN 'plan' THEN 2 WHEN 'quick' THEN 3 ELSE 4 END,
            s.id DESC LIMIT 9""").fetchall()
        if items:
            title = "first 8 open tasks" if len(items)>8 else "here’s what’s still on your list"
            return title + "".join("\n- " + ("" if r["reviewed"] else "proposed · ") + r["text"][:300] for r in items[:8])
        return "your list is empty"
    return "your inbox isn’t set up here yet"


def command_reply(result):
    if isinstance(result, list):
        return "\n".join(f"{r['goal']} ({r['state']})" for r in result) or "Nothing is running right now."
    if "job" in result:
        return {"paused":"Paused.", "queued":"I’ll pick that up.", "stopped":"Stopped."}.get(
            result["state"], "Updated.")
    return result.get("reply") or " ".join(str(v) for v in result.values())


def bubbles(kind, text):
    if kind == "paused":
        return ["I couldn’t finish that. I’ve paused it so we can check what happened."]
    if kind == "attention" and text.startswith("Payment"):
        return ["I couldn’t confirm the payment. Please check the receipt before trying again."]
    if text.startswith("Auto offline. Local text only #"):
        return ["I’m offline. I can still chat, but I can’t start any work."]
    text = re.sub(r"^(?:Queued #\d+ · [^\n]+? · |#\d+ · |Local draft · no actions taken · )", "", text)
    text = text.removesuffix(" [truncated]") + ("…" if text.endswith(" [truncated]") else "")
    return re.split(r"\n\s*\n", text.strip(), maxsplit=3) if text.strip() else ["Could you say that again?"]


def plain_text(text):
    """Clean prose only. Keep amounts, identifiers and the journal intact."""
    text = re.sub(r"(?m)^[ \t]*(?:[-*_]{3,}|[—–]{2,})[ \t]*$", "", text)
    text = re.sub(r"(?m)^[ \t]*(?:#{1,6}[ \t]+|> +|\x60\x60\x60\w* *$)", "", text)
    text = re.sub(r"(?m)^[ \t]*(?:[*•+–—]|\d+[.)]) +", "- ", text)
    text = re.sub(r"(?<!\w)(\*\*|__|~~|\x60|\*|_|~)(?=\S)([^\n]+?)(?<!\s)\1(?!\w)",r"\2",text)
    text = re.sub(r"(?i)^\s*(?:answer|response|antwort|kurzantwort|short answer|kurz)\s*:\s*(?=\S)", "", text)
    text = re.sub(r"(?i) \(((?:like|such as|for example|zum beispiel) [^()\n]+)\)(?=[.!?]?$)", r", \1", text)
    # Unwrap complete asides before splitting sentences. Keep dates, amounts and code intact.
    text = re.sub(r"(?m)^\(([^()\n]+[.!?])\)[ \t]*$", r"\1", text)
    text = re.sub(r"(?<=\d)[–—](?=\d)", "-", text)
    return re.sub(r"[ \t]*[–—][ \t]*", ", ", text)


def casual(line):
    # Only presentation changes. Preserve questions, initialisms, links and ellipses.
    if line.startswith(("https://","http://","- ")) or "@" in line.split(" ",1)[0]:
        return line
    if not (len(line)>1 and line[:2].isalpha() and line[:2].isupper()):
        line = line[:1].lower()+line[1:]
    return line if line.endswith("…") or line.endswith("...") else line.rstrip(".!") or line


def chat_page(db, event_id, text, position=0, capacity=4, informal=False):
    """Page the original journal entry, with no model call and no second copy."""
    parts = []
    if informal and text.startswith(("i meant “","ich meinte „")) and len(text)<=120:
        return [text]
    for paragraph in bubbles("done",text):
        paragraph = re.sub(r"\[([^\]\n]+)\]\((https?://[^\s]+)\)",r"\1\n\2",paragraph)
        for piece in re.split(r"(https?://\S+)", paragraph):
            if piece.startswith(("https://", "http://")):
                parts.append(piece)
                continue
            for thought in re.split(r"\n+|(?<=[.!?])\s+(?=[A-ZÄÖÜ])", plain_text(piece)):
                # Keep a short sentence together instead of sending the last word alone.
                width = 140 if informal and len(thought)<=140 else 120
                for line in textwrap.wrap(thought,width=width,break_on_hyphens=False):
                    if (line.startswith("- ") and parts and parts[-1].startswith("- ")
                            and len(parts[-1])+len(line)<120):
                        parts[-1] += "\n"+line
                    else:
                        parts.append(line)
    if informal:
        capacity = min(capacity,3)
        parts = [casual(part) for part in parts]
        if len(parts)>1 and parts[0].endswith(":") and parts[1].startswith("- ") and parts[0].casefold().startswith(("here’s ","here's ")):
            parts.pop(0)
        if len(parts)>1 and parts[-1].casefold().strip() in ("just ask","just ask me","frag einfach"):
            parts.pop()
        parts = [part for i,part in enumerate(parts)
                 if not i or part!=parts[i-1] or len(part)>90 or part.startswith(("- ","http"))]
    rest = parts[position:]
    db.execute("DELETE FROM wa_more WHERE event=?",(event_id,))
    if len(rest)<=capacity:
        return rest or ["That’s everything I have."]
    db.execute("INSERT INTO wa_more VALUES(?,?)",(event_id,position+capacity))
    return rest[:capacity]


def queue_reports(s):
    with s.db(True) as db:
        # The first bubble owns the event. Insert the remainder in the same transaction.
        events = db.execute("""SELECT e.id,e.kind,e.text,e.job,j.project,j.kind AS job_kind,j.goal,j.created FROM events e JOIN jobs j ON j.id=e.job
            WHERE e.kind IN ('done','paused','waiting','attention')
            AND (j.kind!='chat' OR j.id>coalesce((SELECT CAST(text AS INTEGER) FROM events
                 WHERE kind='new-chat' ORDER BY id DESC LIMIT 1),0))
            AND NOT EXISTS (SELECT 1 FROM outgoing o WHERE o.event=e.id)
            AND (j.origin LIKE 'wa:%' OR EXISTS (SELECT 1 FROM jobs p
                WHERE p.origin LIKE 'wa:%' AND j.origin LIKE 'child:'||p.id||':%'))
            ORDER BY e.id""").fetchall()
        stats = db.execute("SELECT stats FROM wa_options WHERE id=1").fetchone()[0]
        for e in events:
            if e["kind"] in ("done", "paused") and e["project"]=="blog" and e["job_kind"]=="local":
                replies = ["Your draft is ready. It’s still private." if e["kind"]=="done" else "i couldn’t write that draft, it’s paused"]
            elif e["kind"]=="done" and e["project"] not in ("remember","recall"):
                informal = os.getenv("EMIN_ASSISTANT")=="1" and e["job_kind"]=="chat"
                prefix = []
                if informal and e["project"]=="voice" and not db.execute(
                        "SELECT 1 FROM ticks WHERE name='wa-preview' AND last=0").fetchone():
                    row = db.execute("SELECT kind,text FROM events WHERE job=? AND kind IN ('voice-topic','voice-recap','voice-topic-de','voice-recap-de') ORDER BY id DESC LIMIT 1",
                                     (e["job"],)).fetchone()
                    if row:
                        from .voice import preview
                        prefix = [plain_text(preview(s.home,row)).strip()]
                replies = prefix + chat_page(db,e["id"],e["text"],capacity=4-len(prefix),informal=informal)
            else:
                replies = bubbles(e["kind"], e["text"])
            if stats:
                replies[-1] += metrics.footer(db, e["job"])
            for i, reply in enumerate(replies):
                db.execute("INSERT INTO outgoing(event,text,state,chat_job) VALUES(?,?,'queued',?)",
                           (None if i else e["id"], reply[:4096],e["job"] if e["job_kind"]=="chat" else None))
        if not active(s,"reminders"):
            return
        # Consume one repeat per outbox row, never per send attempt.
        for r in db.execute("""SELECT r.* FROM wa_reminders r JOIN wa ON wa.owner=r.owner
                WHERE r.remaining>0 AND r.due<=? AND NOT EXISTS
                (SELECT 1 FROM outgoing WHERE id=r.pending AND state='queued')""", (time.time(),)).fetchall():
            text = r["text"]
            pending = db.execute("INSERT INTO outgoing(text,state) VALUES(?,'queued')", (text,)).lastrowid
            db.execute("UPDATE wa_reminders SET pending=?, remaining=remaining-1 WHERE id=?", (pending, r["id"]))


def deliver(s, send):
    queue_reports(s)
    with s.db(True) as db:
        owner = db.execute("SELECT owner FROM wa").fetchone()[0]
        checkins.expire(db,owner)
        # A reset can happen between bubbles or while a retryable send is in flight.
        db.execute("""UPDATE outgoing SET state='cancelled' WHERE state='queued' AND (
            chat_job<=(SELECT CAST(text AS INTEGER) FROM events WHERE kind='new-chat' ORDER BY id DESC LIMIT 1)
            OR EXISTS(SELECT 1 FROM events e WHERE e.id=outgoing.event AND e.kind='owner-read'
                AND e.id<(SELECT max(id) FROM events WHERE kind='new-chat')))""")
        row = db.execute("""SELECT o.*, r.schedule FROM outgoing o LEFT JOIN wa_reminders r ON r.pending=o.id
            WHERE o.state='queued' AND (r.id IS NULL OR (r.owner=? AND r.due IS NOT NULL AND ?))
            ORDER BY o.id LIMIT 1""", (owner,active(s,"reminders"))).fetchone()
        if not row:
            return
        db.execute("UPDATE outgoing SET state='unknown' WHERE id=?", (row["id"],))
        if row["schedule"]:
            # Start the next interval here, even if this row waited through a long outage.
            db.execute("UPDATE wa_reminders SET due=? WHERE pending=?", (next_due(row["schedule"]), row["id"]))
    state = "sent"
    try:
        send({"messaging_product": "whatsapp", "to": owner, "type": "text", "text": {"body": row["text"]}})
    except urllib.error.HTTPError as exc:
        if exc.code not in (429, 503):
            raise
        state = "queued"
    with s.db(True) as db:
        # A pause during the network call cannot cancel a row marked unknown.
        if state=="queued" and db.execute("""SELECT 1 FROM wa_brief b JOIN events e ON b.event=e.id
                JOIN wa_daily d ON d.owner=b.owner WHERE b.event=? AND instr(d.muted,substr(e.kind,7))>0""",
                (row["event"],)).fetchone():
            state = "cancelled"
        db.execute("UPDATE outgoing SET state=? WHERE id=?", (state, row["id"]))
    return state


def bridge(s):
    key = (s.home / "whatsapp.key").read_text().strip()
    lock = (s.home / "whatsapp.lock").open("a")
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    init(s)
    voice = active(s,"voice") and json.loads((s.home/"config.json").read_text()).get("voice") is True
    if voice:
        from .voice import worker
        threading.Thread(target=worker,args=(s,key,request),daemon=True).start()

    def sender():
        while True:
            try:
                sent = deliver(s, lambda msg: request(key, "/messages", msg))
                time.sleep(12 if sent == "queued" else 5.1 if sent else .5)
            except Exception as exc:
                print("WhatsApp send unresolved. Inspect outgoing.", type(exc).__name__, flush=True)
                time.sleep(10)

    threading.Thread(target=sender, daemon=True).start()
    while True:
        start = time.monotonic()
        params = {"timeout": 15, "limit": 50}
        offset = s.rows("SELECT cursor FROM wa")[0]["cursor"]
        if offset is not None:
            params["offset"] = offset
        try:
            page = request(key, "/updates?" + urllib.parse.urlencode(params))
            if page:
                ingest(s, page, voice)
            try:
                checkins.tick(s)
            except Exception as exc:
                print("Check-in unavailable", type(exc).__name__, flush=True)
        except (OSError, ValueError, KeyError) as exc:
            print("WhatsApp polling failed", type(exc).__name__, getattr(exc, "code", ""), flush=True)
            time.sleep(15)
        time.sleep(max(0, 4.1 - (time.monotonic() - start)))
