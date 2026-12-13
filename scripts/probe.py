"""Loopback test chat. One synthetic WhatsApp owner and one isolated durable home."""
import argparse
import fcntl
import hmac
import json
import os
import secrets
import signal
import subprocess
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from emin import agents, diagnostics, features, runtime, whatsapp
from .assistant import Board
from .intent import Intent

OWNER = "user:probe"
CONTROLS = {"/new", "/inbox", "/remember", "/recall", "/remind", "/stats", "/feedback", "/more", "/full"}


def revision():
    try:
        return subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=Path(__file__).parents[1],
                                       stderr=subprocess.DEVNULL, timeout=3, text=True).strip()
    except (OSError, subprocess.SubprocessError):
        return "unknown"


@contextmanager
def isolated(profile, home, weights):
    profile, home = profile.resolve(), home.resolve()
    if profile == home or profile in home.parents or home in profile.parents:
        raise ValueError("Use a separate probe home")
    cfg = agents.configuration(profile)
    if cfg["cea_model"] != "local":
        raise ValueError("A local profile is required")
    local = dict(url=diagnostics.endpoint(cfg["local"]["url"]), model=cfg["local"]["model"])
    switches = {k: features.permits(cfg, k) for k in
                ("memory", "inbox", "decisions", "discovery", "reminders", "reflection", "status")}
    config = dict(cea_model="local", work_model="local", local=local, memory="off", tools={},
                  delegate=False, paymentrequired=False, circle=False, features=dict(switches, drafts=False))
    home.mkdir(mode=0o700, parents=True, exist_ok=True)
    marker = home / ".emin-probe"
    if not marker.is_file() and any(home.iterdir()):
        raise ValueError("Use an empty or previously initialized probe home")
    with marker.open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        store = runtime.setup(home)
        (home / "config.json").write_text(json.dumps(config))
        style = profile / "WHATSAPP.md"
        (home / "WHATSAPP.md").write_text((style if style.is_file() else agents.ROOT / style.name).read_text())
        whatsapp.init(store)
        if store.rows("SELECT 1 FROM wa WHERE owner IS NOT NULL AND owner!=?", OWNER):
            raise ValueError("Unexpected owner")
        board = Board(store, Intent(weights))
        board.decide({"goal": ""})
        agent = agents.Agents(store)
        agent.decide = board.decide
        with agent.pool:
            # Discard undelivered bubbles from interrupted requests before accepting a new one.
            store.recover()
            while whatsapp.deliver(store, lambda msg: None):
                pass
            yield lambda text: chat(store, board, agent, text)


def chat(store, board, agent, text):
    mid = secrets.token_hex(16)
    msg = {"from": OWNER, "type": "text", "id": mid, "text": {"body": text}}
    page = {"next_offset": 0, "entry": [{"changes": [{"field": "messages", "value": {"messages": [msg]}}]}]}
    whatsapp.ingest(store, page)
    board.collect()
    rows = store.rows("SELECT id FROM jobs WHERE kind='chat' AND origin=?", "wa:" + mid)
    if rows:
        agent.run(store.claim("chat", seconds=75, only=rows[0]["id"]))
    replies = []
    while whatsapp.deliver(store, lambda msg: replies.append(msg["text"]["body"])):
        pass
    if not replies:
        raise RuntimeError("Missing reply")
    return replies


def handler(token, respond):
    rev = revision()

    class Handler(BaseHTTPRequestHandler):
        timeout = 10

        def log_message(self, *args):
            pass  # Includes the raw request line on malformed requests.

        def reply(self, code, **data):
            payload = json.dumps(data).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(payload)

        def do_GET(self):
            if self.path == "/ready":
                return self.reply(200, status="ok", revision=rev)
            self.reply(404, error="not found")

        def do_POST(self):
            if self.path != "/chat":
                return self.reply(404, error="not found")
            auth = self.headers.get_all("Authorization", [])
            if len(auth) != 1 or not hmac.compare_digest(auth[0].encode(), b"Bearer " + token):
                return self.reply(401, error="unauthorized")
            if self.headers.get_content_type() != "application/json":
                return self.reply(415, error="expected JSON")
            try:
                length, = self.headers.get_all("Content-Length", [])
                if "Transfer-Encoding" in self.headers or not length.isdecimal() or not 0 < int(length) <= 32768:
                    raise ValueError
                raw = self.rfile.read(int(length))
                if len(raw) != int(length):
                    raise ValueError
                body = json.loads(raw.decode())
                if not isinstance(body, dict) or set(body) != {"text"}:
                    raise ValueError
                text = body["text"]
                if not isinstance(text, str) or not text.strip() or len(text) > 4096 or "\0" in text:
                    raise ValueError
                text.encode()  # Reject unpaired surrogate escapes before inserting into SQLite.
            except (ValueError, RecursionError):
                return self.reply(400, error="expected one text field, 1-4096 characters")
            command = text.split()[0]
            if command.startswith("/") and command not in CONTROLS:
                return self.reply(400, error="unsupported command")
            try:
                replies = respond(text)
            except Exception:
                return self.reply(500, error="chat failed")
            self.reply(200, replies=replies)

    return Handler


def serve(server):
    # A service restart must finish the current turn before releasing the home lock.
    stopping = False

    def stop(signum, frame):
        nonlocal stopping
        stopping = True

    signal.signal(signal.SIGTERM, stop)
    server.timeout = .5
    while not stopping:
        server.handle_request()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=18790)
    parser.add_argument("--profile", type=Path, default=Path.home() / ".emin")
    parser.add_argument("--home", type=Path, default=Path.home() / ".local/state/emin-probe")
    parser.add_argument("--weights", type=Path, default=Path.home() / ".cache/emin-e5")
    parser.add_argument("--token-file", type=Path, required=True)
    args = parser.parse_args()
    os.umask(0o077)
    os.environ.update(EMIN_ASSISTANT="1", EMIN_E5_DIR=str(args.weights), OPENBLAS_NUM_THREADS="1")
    token = args.token_file.read_bytes().strip()
    if not token or any(c < 33 or c > 126 for c in token):
        parser.error("Expected a single nonempty ASCII bearer token")
    # HTTPServer serializes the full ingest, model turn and delivery cycle.
    with isolated(args.profile, args.home, args.weights) as respond:
        with HTTPServer(("127.0.0.1", args.port), handler(token, respond)) as server:
            serve(server)


if __name__ == "__main__":
    main()
