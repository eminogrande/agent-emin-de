"""Owner-only local check-ins. The WhatsApp poller supplies the clock."""
import os
import re
import subprocess
import time
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .agents import memory
from .store import event

SLOTS = ("morning", "evening", "idle")


def setup(db):
    db.execute("""CREATE TABLE IF NOT EXISTS wa_daily(
        owner TEXT PRIMARY KEY, zone TEXT, seen REAL, muted TEXT DEFAULT '',
        morning TEXT, evening TEXT, idle REAL, topic INTEGER)""")
    db.execute("""CREATE TABLE IF NOT EXISTS wa_brief(
        event INTEGER PRIMARY KEY, owner TEXT, expires REAL)""")
    db.execute("INSERT OR IGNORE INTO wa_daily(owner) SELECT owner FROM wa WHERE owner IS NOT NULL")


def activity(db, owner):
    db.execute("""INSERT INTO wa_daily(owner,seen) VALUES(?,?)
        ON CONFLICT(owner) DO UPDATE SET seen=excluded.seen""", (owner,time.time()))


def local(now, zone):
    return datetime.fromtimestamp(now, ZoneInfo(zone) if zone else None)


def dated(db, owner, kind, text):
    zone = db.execute("SELECT zone FROM wa_daily WHERE owner=?",(owner,)).fetchone()[0]
    day = local(time.time(),zone).date()
    if kind.casefold() in ("tomorrow","morgen"):
        return f"plan {day+timedelta(days=1)} {text}"
    return f"diary {day} {text}"


def expire(db, owner):
    db.execute("""UPDATE outgoing SET state='cancelled' WHERE state='queued' AND EXISTS
        (SELECT 1 FROM wa_brief b WHERE b.event=outgoing.event AND
        (b.owner IS NOT ? OR b.expires<=? OR ?=0))""",
        (owner,time.time(),int(os.getenv("EMIN_ASSISTANT")=="1")))


def control(db, owner, text):
    """Only called for a typed and authenticated owner message."""
    zone = re.fullmatch(r"check-ins in (\S+)", text, re.I)
    switch = re.fullmatch(r"(stop|pause|resume|start) (?:(morning|evening|idle) )?check[- ]?ins[.!]?",text.casefold())
    if zone:
        try:
            ZoneInfo(zone[1])
        except (ValueError,ZoneInfoNotFoundError):
            return "try a city like Europe/Berlin"
        db.execute("UPDATE wa_daily SET zone=? WHERE owner=?", (zone[1],owner))
        slots = SLOTS
        reply = "i’ll use "+zone[1]+" time"
    elif switch:
        slots = [switch[2]] if switch[2] else SLOTS
        muted = set(db.execute("SELECT muted FROM wa_daily WHERE owner=?",(owner,)).fetchone()[0].split())
        stop = switch[1] in ("pause","stop")
        muted.difference_update(slots)
        if stop:
            muted.update(slots)
        db.execute("UPDATE wa_daily SET muted=? WHERE owner=?", (" ".join(sorted(muted)),owner))
        reply = ((switch[2]+" ") if switch[2] else "")+"check-ins "+("paused" if stop else "back on")
    else:
        return
    for slot in slots:
        db.execute("""UPDATE outgoing SET state='cancelled' WHERE state='queued'
            AND event IN (SELECT id FROM events WHERE kind=?)""",("brief-"+slot,))
    return reply


def short(text):
    line = " ".join(text.split())
    return line if len(line)<=90 else line[:87].rstrip()+"…"


def reviewed(db):
    if db.execute("SELECT count(*) FROM sqlite_master WHERE name IN ('feedback','suggestions')").fetchone()[0]!=2:
        return
    return db.execute("""SELECT s.id,s.text FROM suggestions s JOIN feedback f USING(text,kind,priority)
        WHERE s.archived=0 AND s.kind='task' AND s.priority IN ('now','plan') AND s.revision>0
        ORDER BY s.priority='now' DESC,s.id DESC LIMIT 1""").fetchone()


def plan(store, day):
    # Never wake personal memory or send unrelated diary notes to the phone.
    pattern = rf"^#\d+ \S+ plan {day} "
    try:
        result = memory(store,"personal","recall",pattern)
    except (OSError,subprocess.SubprocessError):
        return None
    return next((short(re.sub(pattern,"",line)) for line in reversed(result.splitlines())
                 if re.match(pattern,line)),None)


def question(task):
    text = short(task["text"]).rstrip(".?!")
    if text[:1].isupper() and text[1:2].islower():
        text = text[:1].lower()+text[1:]
    return "still want to "+text+"?"


def morning(db, now, day, task, note):
    lines = ["good morning"]
    if note:
        lines.append("you wanted to "+note.rstrip("."))
    if task and short(task["text"]).casefold() != (note or "").casefold():
        lines.append(question(task))
    todo = db.execute("""SELECT text FROM wa_reminders WHERE owner=(SELECT owner FROM wa)
        AND remaining>0 AND due>=? AND due<? ORDER BY due LIMIT 1""",(now,day)).fetchone()
    work = db.execute("""SELECT state,count(*) FROM jobs WHERE kind='work' AND origin LIKE 'wa:%'
        AND (state IN ('paused','queued','running') OR (state='done' AND id IN
        (SELECT job FROM events WHERE kind='done' AND at>=?))) GROUP BY state
        ORDER BY state='paused' DESC,state='done' LIMIT 1""",(now-86400,)).fetchone()
    if todo:
        lines.append("later today, "+short(todo[0]))
    if work and len(lines)<4:
        lines.append(f"{work[1]} {'task' if work[1]==1 else 'tasks'} {work[0]}")
    if len(lines)==1:
        lines.append("what would you like to focus on today?")
    return lines


def due(row, now):
    wall = local(now,row["zone"])
    day = wall.date().isoformat()
    if wall.hour in (8,9) and row["morning"]!=day:
        slot = "morning"
    elif wall.hour in (20,21) and row["evening"]!=day:
        slot = "evening"
    elif (10<=wall.hour<19 and row["seen"] is not None and now-row["seen"]>=36000
          and (row["idle"] is None or (row["idle"]<row["seen"] and now-row["idle"]>=86400))):
        slot = "idle"
    else:
        return
    if slot not in row["muted"].split():
        return slot,day


def tick(store):
    if os.getenv("EMIN_ASSISTANT")!="1":
        return
    now = time.time()
    query = "SELECT d.* FROM wa_daily d JOIN wa USING(owner)"
    rows = store.rows(query)
    target = rows and due(rows[0],now)
    if not target:
        return
    slot,day = target
    # The memory subprocess runs outside the transaction and only for the morning slot.
    note = plan(store,day) if slot=="morning" else None
    with store.db(True) as db:
        row = db.execute(query).fetchone()
        if not row or row["owner"]!=rows[0]["owner"] or row["zone"]!=rows[0]["zone"] or due(row,now)!=target:
            return
        task = reviewed(db) if slot!="evening" else None
        if slot=="idle":
            db.execute("UPDATE wa_daily SET idle=? WHERE owner=?",(now,row["owner"]))
            if not task or row["topic"]==task["id"]:
                return
            lines = [question(task)]
        elif slot=="morning":
            end = local(now,row["zone"]).replace(hour=0,minute=0,second=0,microsecond=0)+timedelta(days=1)
            lines = morning(db,now,end.timestamp(),task,note)
            db.execute("UPDATE wa_daily SET morning=? WHERE owner=?",(day,row["owner"]))
        else:
            lines = ["what would you like to remember about today?", "anything in mind for tomorrow?"]
            db.execute("UPDATE wa_daily SET evening=? WHERE owner=?",(day,row["owner"]))
        if slot!="evening":
            db.execute("UPDATE wa_daily SET topic=? WHERE owner=?",(task["id"] if task else None,row["owner"]))
        for line in lines:
            event(db,None,"brief-"+slot,line)
            eid = db.execute("SELECT last_insert_rowid()").fetchone()[0]
            db.execute("INSERT INTO wa_brief VALUES(?,?,?)",(eid,row["owner"],now+3600))
            db.execute("INSERT INTO outgoing(event,text,state) VALUES(?,?,'queued')",(eid,line))
