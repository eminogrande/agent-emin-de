"""Private Pi Inbox. Only reads new chat jobs. Writes proposals and owner labels."""
import argparse
import json
import os
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from emin.store import Store, event
from emin.features import CONTEXT, enabled, question_pair
from . import intent


class Board:
    def __init__(self, store, model):
        self.store, self.model = store, model
        self.labels = {}
        with store.db(True) as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS inbox_cursor(id INTEGER PRIMARY KEY, last INTEGER);
                INSERT OR IGNORE INTO inbox_cursor SELECT 1,coalesce(max(id),0) FROM jobs;
                CREATE TABLE IF NOT EXISTS suggestions(
                  id INTEGER PRIMARY KEY, source INTEGER, part INTEGER, text TEXT, kind TEXT,
                  project TEXT, priority TEXT, archived INTEGER DEFAULT 0, revision INTEGER DEFAULT 0,
                  UNIQUE(source,part));
                CREATE TABLE IF NOT EXISTS feedback(text TEXT PRIMARY KEY, kind TEXT, project TEXT, priority TEXT);
            """)
        if enabled(self.store,"inbox"):
            self.learn()

    def decide(self, job):
        if not enabled(self.store, "decisions"):
            return "chat", "en"
        if not hasattr(self.model, "decisions"):
            from .decisions import Decisions
            self.model.decisions = Decisions(self.model.embed)
        predict = self.model.decisions.predict_with_language
        text = job["goal"]
        result = predict(text)
        if result[0] == "chat" and (pair := question_pair(text)):
            topic, lang = predict(pair[0])
            if topic != "chat" and topic not in CONTEXT and predict(pair[1])[0] == "chat":
                return topic + "+chat", lang
        return result

    def learn(self):
        rows = self.store.rows("SELECT * FROM feedback ORDER BY rowid DESC LIMIT 256")
        self.labels = {r["text"]:r for r in rows}
        self.model.fit([(r["text"], r["kind"]) for r in rows])

    def suggest(self, text):
        rows = self.model.suggest(text)
        for r in rows:
            if r["text"] in self.labels:
                r.update(self.labels[r["text"]])
        return rows

    def collect(self):
        if not enabled(self.store, "inbox"):
            if self.store.rows("SELECT 1 FROM jobs WHERE id>(SELECT last FROM inbox_cursor) LIMIT 1"):
                with self.store.db(True) as db:
                    db.execute("UPDATE inbox_cursor SET last=(SELECT max(id) FROM jobs)")
            return
        jobs = self.store.rows("""SELECT id,goal FROM jobs WHERE id>(SELECT last FROM inbox_cursor WHERE id=1)
                                AND kind='chat' AND project IN ('inbox','voice') AND origin LIKE 'wa:%' ORDER BY id LIMIT 1""")
        if not jobs:
            return
        job = jobs[0]
        # Never hold the chat database lock while embedding.
        text = job["goal"]
        rows = self.suggest(text) if len(text)<=6000 else [intent.inbox.card(text, "hold")]
        with self.store.db(True) as db:
            for i,r in enumerate(rows):
                db.execute("""INSERT OR IGNORE INTO suggestions(source,part,text,kind,project,priority)
                           VALUES(?,?,?,?,?,?)""", (job["id"],i,r["text"],r["kind"],r["project"],r["priority"]))
            kinds = sorted({r["kind"] for r in rows})
            event(db,job["id"],"sort","E5 · "+"/".join(kinds))
            db.execute("UPDATE inbox_cursor SET last=max(last,?) WHERE id=1", (job["id"],))

    def list(self, archived=False):
        if not enabled(self.store, "inbox"):
            return []
        return self.store.rows("""SELECT id,revision,text,kind,project,priority,archived FROM suggestions
            WHERE archived=? ORDER BY id DESC LIMIT 100""", int(archived))

    def edit(self, data):
        if not enabled(self.store, "inbox"):
            raise ValueError("Inbox disabled")
        op, key, revision = data["op"], data["id"], data["revision"]
        if type(key)!=int or type(revision)!=int:
            raise ValueError()
        with self.store.db(True) as db:
            row = db.execute("SELECT * FROM suggestions WHERE id=? AND revision=?", (key,revision)).fetchone()
            if not row:
                raise ValueError()
            if op in ("archive","restore"):
                db.execute("UPDATE suggestions SET archived=?,revision=revision+1 WHERE id=?",(op=="archive",key))
                return
            kind, project = data["kind"], data["project"].strip()
            priority = data.get("priority") if kind=="task" else None
            if (op!="teach" or kind not in intent.inbox.LABELS or kind=="detail" or not 1<=len(project)<=64
                    or (kind=="task" and priority not in ("now","plan","later","quick"))):
                raise ValueError()
            db.execute("UPDATE suggestions SET kind=?,project=?,priority=?,revision=revision+1 WHERE id=?",
                       (kind,project,priority,key))
            db.execute("INSERT OR REPLACE INTO feedback VALUES(?,?,?,?)",(row["text"],kind,project,priority))
        self.learn()


def local_server(board, port):

    class Server(HTTPServer):
        def service_actions(self):
            board.collect()

    class Handler(BaseHTTPRequestHandler):
        def send_data(self, body, mime="application/json"):
            self.send_response(200)
            self.send_header("Content-Type", mime+"; charset=utf-8")
            self.send_header("Cache-Control","no-store")
            self.send_header("Content-Security-Policy","default-src 'none'; connect-src 'self'; "
                             "style-src 'unsafe-inline'; script-src 'unsafe-inline'; frame-ancestors 'none'")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.path=="/ready" and self.headers.get("Host")==host:
                return self.send_data(b'{"service":"emin-inbox"}')
            if not enabled(board.store,"inbox") or self.headers.get("Host")!=host or self.path not in ("/","/inbox"):
                return self.send_error(404)
            page = Path(__file__).with_name("inbox.html").read_text()
            self.send_data(page.replace('lang="en"', 'lang="en" data-owner').encode(),"text/html")

        def do_POST(self):
            if (self.path not in ("/inbox","/decision") or self.headers.get("Host")!=host or
                    self.headers.get("Origin")!="http://"+host or self.headers.get_content_type()!="application/json"):
                return self.send_error(403)
            try:
                size = int(self.headers["Content-Length"])
                if not 0 < size <= 72032:
                    raise ValueError()
                data = json.loads(self.rfile.read(size))
                if self.path=="/decision":
                    if type(data["job"]) is not int:
                        raise ValueError()
                    rows = board.store.rows("""SELECT goal FROM jobs WHERE id=? AND state='running'
                        AND kind='chat' AND project IN ('inbox','voice') AND origin LIKE 'wa:%'""", data["job"])
                    if not rows:
                        return self.send_error(404)
                    result = board.decide(rows[0])
                elif not enabled(board.store, "inbox"):
                    return self.send_error(404)
                elif data.get("op")=="list":
                    result = board.list(data.get("archived") is True)
                elif "op" in data:
                    board.edit(data)
                    result = {}
                else:
                    result = board.suggest(data["text"])
            except (ValueError, KeyError, AttributeError, TypeError, OverflowError):
                return self.send_error(400)
            self.send_data(json.dumps(result).encode())

    server = Server(("127.0.0.1",port),Handler)
    host = f"127.0.0.1:{server.server_port}"
    return server


def serve(board, port):
    with local_server(board, port) as server:
        server.serve_forever(poll_interval=.12)


if __name__=="__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--home",type=Path,default=Path.home()/".emin")
    parser.add_argument("--weights",type=Path,default=Path.home()/".cache"/"emin-e5")
    parser.add_argument("--port",type=int,default=18788)
    parser.add_argument("--download",action="store_true")
    parser.add_argument("--check",action="store_true")
    args = parser.parse_args()
    if args.download:
        intent.weights(args.weights, download=True)
    model = intent.Intent(args.weights)
    if args.check:
        intent.check(model)
    else:
        if not (args.home/"state.db").is_file():
            parser.error("Select the existing agent home")
        board = Board(Store(args.home),model)
        board.decide({"goal":""})  # Warm the small classifier before the first request.
        serve(board,args.port)
