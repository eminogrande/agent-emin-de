"""Local owner tools. No listener, remote URLs, client-selected files or implicit home."""
import argparse
import base64
from functools import lru_cache
from importlib.util import find_spec
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

from . import diagnostics, voice
from .agents import memory, personal_notes
from .features import enabled
from .store import Store

LIMIT = 6 * 1024 * 1024
STATUS = ["reviewed", "proposed", "all"]
TOOLS = {
    "status.read": ("Show chat, audio, wallet setup and local controls.", ""),
    "memory.note": ("Save one personal note, one line up to 240 bytes.", "text"),
    "memory.recall": ("Find up to 10 notes by phrase, ignoring case.", "term"),
    "inbox.list": ("Up to 20 open tasks. Use all for suggestions too.", "status"),
    "reminders.list": ("Next 20 reminders, due in Unix seconds.", ""),
    "reminders.create": ("WhatsApp reminder in 10m, 2h or 1d. Set count to repeat.", "text every count"),
    "reminders.cancel": ("Stop a reminder by id from reminders.list.", "id"),
    "discovery.lookup": ("Find a service by name or link. Offline lookup only.", "service"),
    "decisions.classify": ("Classify English or German capability questions only.", "text"),
    "voice.transcribe": ("Transcribe local base64 audio up to 4 MiB and 1 min.", "audio"),
}


class ToolInput(ValueError):
    """Only short repair hints with no owner data may cross the tool boundary."""


def weights():
    return Path(os.environ.get("EMIN_E5_DIR", Path.home()/".cache"/"emin-e5"))


@lru_cache(maxsize=1)
def classifier(folder):
    from scripts.decisions import Decisions
    from scripts.intent import Intent
    return Decisions(Intent(folder).embed)


def available(store, group):
    if not enabled(store, group):
        return False
    if group == "decisions":
        return (all((weights()/name).is_file() for name in ("model_quantized.onnx","tokenizer.json"))
                and all(find_spec(name) for name in ("numpy","onnxruntime","tokenizers")))
    if group == "voice":
        cfg = json.loads((store.home / "config.json").read_text())
        if cfg.get("voice") is not True or not shutil.which("ffmpeg"):
            return False
        if cfg.get("voice_url"):
            try:
                diagnostics.endpoint(cfg["voice_url"])
                return True
            except (ValueError, TypeError, AttributeError):
                return False
        folder = store.home / "voice"
        return os.access(folder / "whisper-cli", os.X_OK) and (folder / "ggml-tiny.bin").is_file()
    required = {"inbox": {"suggestions", "feedback"}, "reminders": {"wa", "wa_reminders"}}
    return group not in required or required[group] <= {
        r["name"] for r in store.rows("SELECT name FROM sqlite_master WHERE type='table'")}


def exposed(store, group, only):
    # Clients with access to the original tool set do not inherit setup details.
    return (only == group if only else group != "status") and available(store, group)


def listing(store, only=None):
    for name, (description, fields) in TOOLS.items():
        group = name.split(".")[0]
        if not exposed(store, group, only):
            continue
        schema = {"type": "object", "properties": {}, "additionalProperties": False}
        for field in fields.split():
            spec = {"type": "string", "minLength": 1}
            if field == "status":
                spec.update(enum=STATUS, default="reviewed")
            elif field == "every":
                spec["pattern"] = "^[1-9][0-9]?[mhd]$"
            elif field == "count":
                spec = {"type": "integer", "minimum": 1, "maximum": 30, "default": 1}
            elif field == "id":
                spec = {"type": "integer", "minimum": 1, "maximum": 10**18 - 1}
            elif group in ("decisions", "discovery", "reminders"):
                spec["maxLength"] = 1000 if group == "reminders" else 500
            if field not in ("status", "count"):
                schema.setdefault("required", []).append(field)
            schema["properties"][field] = spec
        yield {"name": name, "description": description, "inputSchema": schema}


def reminders(store, name, args):
    if name == "reminders.list":
        return store.rows("""SELECT id, text, due, remaining, schedule FROM wa_reminders
            WHERE owner=(SELECT owner FROM wa WHERE id=1) AND due IS NOT NULL AND remaining>0
            ORDER BY due LIMIT 20""")
    from .whatsapp import reminder
    with store.db(True) as db:
        owner = db.execute("SELECT owner FROM wa WHERE id=1").fetchone()[0]
        if not owner:
            raise ToolInput("Pair WhatsApp before setting reminders.")
        if name == "reminders.cancel":
            number = args.get("id")
            if type(number) is not int or not 0 < number < 10**18:
                raise ToolInput("Use a numeric id from reminders.list.")
            reminder(db, owner, f"/remind cancel {number}")
            return {"cancelled": bool(db.total_changes)}
        every, count, text = args.get("every"), args.get("count", 1), args.get("text")
        if not isinstance(every, str) or not re.fullmatch(r"[1-9][0-9]?[mhd]", every):
            raise ToolInput("Set every to 1–99 minutes, hours or days, like 15m, 2h or 1d.")
        if type(count) is not int or not 1 <= count <= 30:
            raise ToolInput("Use a count from 1 to 30, or omit it for one reminder.")
        if not isinstance(text, str) or not text.strip() or len(text) > 1000 or "\0" in text:
            raise ToolInput("Give the reminder text in 1–1000 characters.")
        reminder(db, owner, f"/remind {every} {count} {text.strip()}")
        if not db.total_changes:
            raise ValueError("Reminder not scheduled")
        return {"id": db.execute("SELECT last_insert_rowid()").fetchone()[0]}


def call(store, name, args, only=None):
    if not isinstance(name, str) or name not in TOOLS:
        raise ToolInput("Choose a tool from the local list.")
    group = name.split(".")[0]
    if not exposed(store, group, only):
        raise ToolInput("This tool is unavailable here. Check the local list.")
    field = TOOLS[name][1]
    if not isinstance(args, dict) or args.keys() - set(field.split()):
        raise ToolInput(f"Use only these fields: {field}." if field else "Send an empty object {}.")
    if group == "status":
        from .agents import configuration
        from .profile import snapshot
        return snapshot(store, configuration(store.home))
    if group == "reminders":
        return reminders(store, name, args)
    value = args.get(field, "reviewed" if field == "status" else "")
    if field and (not isinstance(value, str) or not value.strip()):
        raise ToolInput(f"Include {field} as nonempty text.")
    if group == "discovery":
        from .links import lookup
        if len(value)>500:
            raise ToolInput("Use a service name or link up to 500 characters.")
        return lookup(value)
    if group == "decisions":
        if len(value)>500:
            raise ToolInput("Use a question up to 500 characters.")
        topic, language = classifier(weights()).predict_with_language(value)
        return {"topic":topic, "language":language}
    if group == "memory":
        if len(value.encode()) > 240 or any(c in value for c in "\r\n\0"):
            raise ToolInput("Use one line up to 240 bytes.")
        if name == "memory.note":
            memory(store, "personal", "note", value)
            return {"saved": True}
        return personal_notes(store, value)[-10:]
    if group == "inbox":
        if value not in STATUS:
            raise ToolInput("Choose reviewed, proposed or all.")
        return store.rows("""SELECT * FROM (
            SELECT s.text, s.project, s.priority, s.id,
                CASE WHEN s.revision>0 AND f.text IS NOT NULL THEN 'reviewed' ELSE 'proposed' END AS status
            FROM suggestions s LEFT JOIN feedback f USING(text,kind,priority)
            WHERE s.archived=0 AND s.kind='task')
            WHERE ?='all' OR status=? ORDER BY id DESC LIMIT 20""", value, value)
    if group == "voice":
        try:
            raw = base64.b64decode(value, validate=True)
        except ValueError:
            raise ToolInput("Send base64 audio without a file path or URL.") from None
        if not 0 < len(raw) <= voice.LIMIT:
            raise ToolInput("Use an audio clip up to 4 MiB.")
        try:
            return {"text": voice.transcribe(store.home, raw)}
        except voice.LongNote:
            raise ToolInput("Split the recording into clips of one minute or less.") from None
        except subprocess.CalledProcessError as exc:
            if exc.cmd[0] == "ffmpeg":
                raise ToolInput("Send a playable recording such as WAV or Ogg.") from None
            raise


def serve(store, only):
    ready = False
    while line := sys.stdin.buffer.readline(LIMIT + 1):
        if len(line) > LIMIT:
            return  # Do not interpret the rest of an oversized frame as another request.
        reply = {"jsonrpc": "2.0", "id": None}
        try:
            req = json.loads(line)
            if not isinstance(req, dict) or req.get("jsonrpc") != "2.0" or not isinstance(req.get("method"), str):
                reply["error"] = {"code": -32600, "message": "Invalid request"}
            elif "id" not in req:
                continue  # Notifications never call tools.
            else:
                reply["id"] = req["id"]
                method, params = req["method"], req.get("params", {})
                if not isinstance(params, dict) or type(req["id"]) not in (str, int):
                    raise ValueError()
                if method == "initialize":
                    version = params.get("protocolVersion")
                    if version not in ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05"):
                        version = "2025-06-18"
                    reply["result"] = {"protocolVersion": version, "capabilities": {"tools": {}},
                                       "serverInfo": {"name": "emin-offline", "version": "1"}}
                    ready = True
                elif method == "ping":
                    reply["result"] = {}
                elif not ready:
                    reply["error"] = {"code": -32600, "message": "Initialize first"}
                elif method == "tools/list":
                    reply["result"] = {"tools": list(listing(store, only))}
                elif method == "tools/call":
                    result = call(store, params.get("name"), params.get("arguments", {}), only)
                    reply["result"] = {"content": [{"type": "text", "text": json.dumps(result, ensure_ascii=False, separators=(",", ":"))}]}
                else:
                    reply["error"] = {"code": -32601, "message": "Unknown method"}
        except json.JSONDecodeError:
            reply["error"] = {"code": -32700, "message": "Invalid JSON"}
        except ToolInput as exc:
            reply["error"] = {"code": -32602, "message": str(exc)}
        except ValueError:
            reply["error"] = {"code": -32602, "message": "Check enabled tools and arguments"}
        except Exception:
            reply["error"] = {"code": -32603, "message": "Local tool failed"}
        print(json.dumps(reply), flush=True)


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--home", type=Path, required=True)
    parser.add_argument("--only", choices=sorted({name.split(".")[0] for name in TOOLS}))
    cmds = parser.add_subparsers(required=True, dest="cmd")
    cmds.add_parser("list")
    cmds.add_parser("mcp")
    run = cmds.add_parser("call")
    run.add_argument("name")
    run.add_argument("arguments", help="JSON object, or - to read stdin")
    args = parser.parse_args()
    home = args.home.expanduser().resolve()
    if not all((home / f).is_file() for f in ("state.db", "config.json")):
        parser.error("Choose an initialized local home")
    store = Store(home)
    if args.cmd == "mcp":
        return serve(store, args.only)
    try:
        if args.cmd == "list":
            result = list(listing(store, args.only))
        else:
            raw = sys.stdin.buffer.read(LIMIT + 1) if args.arguments == "-" else args.arguments.encode()
            if len(raw) > LIMIT:
                parser.error("Request too large")
            try:
                arguments = json.loads(raw)
            except (json.JSONDecodeError, UnicodeDecodeError):
                raise ToolInput("Send arguments as a JSON object.") from None
            result = call(store, args.name, arguments, args.only)
        print(json.dumps(result, ensure_ascii=False))
    except ToolInput as exc:
        parser.error(str(exc))
    except Exception:
        parser.error("Local tool failed. Check enabled tools and arguments")


if __name__ == "__main__":
    main()
