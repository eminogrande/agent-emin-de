"""Owner-only local check-ins. The WhatsApp poller supplies the clock."""
import os
import re
import subprocess
import time
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .agents import memory
from .features import enabled
from .store import event

SLOTS = ("morning", "evening", "return")


def preset(store):
    """Plain text only. A broken local edit must never take down chat."""
    if not enabled(store, "reflection"):
        return
    try:
        text = (store.home/"skills/reflection/SKILL.md").read_text()
        fields = dict(re.findall(r"^- (\w+) = (.{1,200})$", text, re.M))
        if not all(k in fields for k in "return greeting plan task reminder work empty reflect tomorrow".split()):
            return
        for k in ("after","morning","evening"):
            fields[k] = int(fields[k])
        if 0<fields["after"]<=8760 and 0<=fields["morning"]<fields["evening"]<=23:
            return fields
    except (OSError,KeyError,ValueError):
        return


def setup(db):
    db.execute("""CREATE TABLE IF NOT EXISTS wa_daily(
        owner TEXT PRIMARY KEY, zone TEXT, seen REAL, muted TEXT DEFAULT '',
        morning TEXT, evening TEXT)""")
    db.execute("""CREATE TABLE IF NOT EXISTS wa_return(
        owner TEXT PRIMARY KEY, origin TEXT, arrived REAL)""")
    db.execute("""UPDATE outgoing SET state='cancelled' WHERE state='queued'
        AND event IN (SELECT id FROM events WHERE kind='brief-idle')""")
    db.execute("""CREATE TABLE IF NOT EXISTS wa_brief(
        event INTEGER PRIMARY KEY, owner TEXT, expires REAL)""")
    db.execute("INSERT OR IGNORE INTO wa_daily(owner) SELECT owner FROM wa WHERE owner IS NOT NULL")


def activity(db, owner, store=None, mid=None):
    now = time.time()
    if store and os.getenv("EMIN_ASSISTANT")=="1" and (cfg:=preset(store)):
        db.execute("""INSERT OR REPLACE INTO wa_return
            SELECT owner,?,? FROM wa_daily WHERE owner=? AND seen<=?""",
            ("wa:"+mid,now,owner,now-3600*cfg["after"]))
    db.execute("""INSERT INTO wa_daily(owner,seen) VALUES(?,?)
        ON CONFLICT(owner) DO UPDATE SET seen=excluded.seen""", (owner,now))


def local(now, zone):
    return datetime.fromtimestamp(now, ZoneInfo(zone))


def dated(db, owner, kind, text):
    zone = db.execute("SELECT zone FROM wa_daily WHERE owner=?",(owner,)).fetchone()[0]
    if not zone:
        return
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
    switch = re.fullmatch(r"(stop|pause|resume|start) (?:(morning|evening|return) )?check[- ]?ins[.!]?",text.casefold())
    if zone:
        try:
            ZoneInfo(zone[1])
        except (ValueError,ZoneInfoNotFoundError):
            return "which time zone should i use?"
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


def reviewed(db, before=None):
    if db.execute("SELECT count(*) FROM sqlite_master WHERE name IN ('feedback','suggestions')").fetchone()[0]!=2:
        return
    return db.execute("""SELECT s.id,s.text FROM suggestions s JOIN feedback f USING(text,kind,priority)
        WHERE s.archived=0 AND s.kind='task' AND s.priority IN ('now','plan') AND s.revision>0
        AND (? IS NULL OR s.source<?)
        ORDER BY (? IS NULL AND s.priority='now') DESC,s.id DESC LIMIT 1""",
        (before,before,before)).fetchone()


def plan(store, day):
    if not enabled(store,"memory"):
        return
    # Never wake personal memory or send unrelated diary notes to the phone.
    pattern = rf"^#\d+ \S+ plan {day} "
    try:
        result = memory(store,"personal","recall",pattern)
    except (OSError,subprocess.SubprocessError):
        return None
    return next((short(re.sub(pattern,"",line)) for line in reversed(result.splitlines())
                 if re.match(pattern,line)),None)


def reflection(store, job):
    """Read-only return context. Never enqueue a message or make a second model call."""
    if not enabled(store,"reflection"):
        return
    with store.db() as db:
        row = db.execute("""SELECT d.zone,d.muted,r.arrived FROM wa_return r
            JOIN wa_daily d USING(owner) JOIN wa USING(owner) WHERE r.origin=?""",
            (job["origin"],)).fetchone()
        if not row or "return" in row["muted"].split():
            return
        task = reviewed(db,job["id"]) if enabled(store,"inbox") else None
        work = db.execute("""SELECT project,state FROM jobs WHERE kind='work'
            AND origin LIKE 'wa:%' AND id<? ORDER BY id DESC LIMIT 1""",(job["id"],)).fetchone()
    cfg = preset(store)
    if not cfg:
        return
    note = plan(store,local(row["arrived"],row["zone"]).date()) if row["zone"] else None
    facts = []
    if task:
        facts.append("Open task: "+short(task["text"]))
    if note:
        facts.append("Today's plan: "+note)
    if work:
        facts.append("Last work: "+short(work["project"])+" "+work["state"])
    if facts:
        return cfg["return"],"\n".join(facts)


def question(task, cfg):
    text = short(task["text"]).rstrip(".?!")
    if text[:1].isupper() and text[1:2].islower():
        text = text[:1].lower()+text[1:]
    return cfg["task"].replace("{text}",text)


def morning(db, now, day, task, note, cfg, reminders=True):
    lines = [cfg["greeting"]]
    if note:
        lines.append(cfg["plan"].replace("{text}",note.rstrip(".")))
    if task and short(task["text"]).casefold() != (note or "").casefold():
        lines.append(question(task,cfg))
    todo = db.execute("""SELECT text FROM wa_reminders WHERE owner=(SELECT owner FROM wa)
        AND remaining>0 AND due>=? AND due<? ORDER BY due LIMIT 1""",(now,day)).fetchone() if reminders else None
    work = db.execute("""SELECT state,count(*) FROM jobs WHERE kind='work' AND origin LIKE 'wa:%'
        AND (state IN ('paused','queued','running') OR (state='done' AND id IN
        (SELECT job FROM events WHERE kind='done' AND at>=?))) GROUP BY state
        ORDER BY state='paused' DESC,state='done' LIMIT 1""",(now-86400,)).fetchone()
    if todo:
        lines.append(cfg["reminder"].replace("{text}",short(todo[0])))
    if work and len(lines)<4:
        lines.append(cfg["work"].replace("{count}",str(work[1])).replace(
            "{noun}","task" if work[1]==1 else "tasks").replace("{state}",work[0]))
    if len(lines)==1:
        lines.append(cfg["empty"])
    return lines


def due(row, now, cfg):
    wall = local(now,row["zone"])
    day = wall.date().isoformat()
    for slot in ("evening","morning"):
        if cfg[slot]<=wall.hour<cfg[slot]+2:
            if row[slot]!=day and slot not in row["muted"].split():
                return slot,day
            return


def tick(store):
    if os.getenv("EMIN_ASSISTANT")!="1":
        return
    now = time.time()
    query = "SELECT d.* FROM wa_daily d JOIN wa USING(owner) WHERE d.zone IS NOT NULL"
    rows = store.rows(query)
    cfg = rows and preset(store)
    target = cfg and due(rows[0],now,cfg)
    if not target:
        return
    slot,day = target
    # The memory subprocess runs outside the transaction and only for the morning slot.
    note = plan(store,day) if slot=="morning" else None
    with store.db(True) as db:
        row = db.execute(query).fetchone()
        if not row or row["owner"]!=rows[0]["owner"] or row["zone"]!=rows[0]["zone"] or due(row,now,cfg)!=target:
            return
        if slot=="morning":
            end = local(now,row["zone"]).replace(hour=0,minute=0,second=0,microsecond=0)+timedelta(days=1)
            task = reviewed(db) if enabled(store,"inbox") else None
            lines = morning(db,now,end.timestamp(),task,note,cfg,enabled(store,"reminders"))
        else:
            lines = [cfg["reflect"],cfg["tomorrow"]]
        db.execute(f"UPDATE wa_daily SET {slot}=? WHERE owner=?",(day,row["owner"]))
        for line in lines:
            event(db,None,"brief-"+slot,line)
            eid = db.execute("SELECT last_insert_rowid()").fetchone()[0]
            db.execute("INSERT INTO wa_brief VALUES(?,?,?)",(eid,row["owner"],now+3600))
            db.execute("INSERT INTO outgoing(event,text,state) VALUES(?,?,'queued')",(eid,line))
