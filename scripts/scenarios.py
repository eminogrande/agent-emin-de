"""Run the real CEA against a local model in disposable state. No external tools or wallet."""
import argparse
import json
import statistics
import sys
import tempfile
import time
import urllib.request
from contextlib import contextmanager
from functools import partial
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from emin import agents, diagnostics, pay, runtime


def endpoint(port, model):
    url = diagnostics.endpoint(f"http://127.0.0.1:{port}/v1/chat/completions")
    ids = [model] if model else diagnostics.models(url)
    if len(ids) != 1:
        raise ValueError("Specify --model ID")
    client = urllib.request.build_opener(urllib.request.ProxyHandler({}), pay.Direct)

    def complete(messages, tools, *, response_format=None):
        data = dict(model=ids[0], messages=messages, stream=False, temperature=0, max_tokens=240)
        if response_format is not None:
            data["response_format"] = response_format
        if tools:
            data["tools"] = tools
        req = urllib.request.Request(url, json.dumps(data).encode(), {"Content-Type": "application/json"})
        with client.open(req, timeout=70) as resp:
            return json.loads(resp.read(256000))

    return ids[0], complete


class Trial(agents.Agents):
    def model(self, job, agent, messages, schemas):
        if len(self.trace) >= 6:
            raise ValueError("Trial call limit")
        response = self.complete(messages, schemas)
        choice = response["choices"][0]
        reply = choice["message"]
        self.trace.append(dict(role=agent, tools=len(schemas), usage=response.get("usage"), finish=choice["finish_reason"],
                               calls=[c["function"] for c in reply.get("tool_calls") or []]))
        if choice["finish_reason"] not in ("stop", "tool_calls"):
            raise ValueError("Incomplete reply")
        return reply

    def external(self, *args):
        raise RuntimeError("External tools disabled")

    def turn(self, text):
        if text.strip() == "/new":
            return runtime.command(self.s, "/new")
        self.trace = []
        start = time.monotonic()
        self.s.submit("inbox", text, "chat")
        job = self.s.claim("chat")
        try:
            reply = self.chat(job)
            self.s.finish(job, reply)
            row = dict(reply=reply)
        except Exception as exc:
            self.s.finish(job, type(exc).__name__, "paused")
            row = dict(error=f"{type(exc).__name__}: {str(exc)[:140]}")
        row.update(seconds=round(time.monotonic()-start, 3), trace=self.trace)
        return row


@contextmanager
def trial(complete, tools=False, memory=True):
    with tempfile.TemporaryDirectory() as folder:
        a = Trial(runtime.setup(folder))
        a.complete = complete
        a.cfg.update(cea_model="auto" if tools else "local", tools={}, local_fallback=False,
                     paymentrequired=False, circle=False, hub="")
        a.mem = "local" if memory else "off"
        with a.pool:
            yield a


def scenarios(complete):
    # A new store per story. /new within a story should retain notes and jobs.
    def run(a, name, text, expected="", word="", state=None):
        row = a.turn(text)
        calls = [fn for turn in row["trace"] for fn in turn["calls"]]
        actual = []
        for fn in calls:
            try:
                args = json.loads(fn["arguments"])
                actual.append(fn["name"] + ("." + args["action"] if "action" in args else ""))
            except (ValueError, KeyError, TypeError):
                actual.append("invalid")
        wanted = [expected] if expected else []
        answer = row.get("reply", "").strip().casefold()
        matches = word in answer if expected else answer.rstrip(".!") == word
        ok = ("error" not in row and actual == wanted and matches
              and "<think>" not in answer and "</think>" not in answer and (state is None or state()))
        return dict(case=name, prompt=text, passed=ok, unexpected=bool(actual and actual != wanted), **row)

    with trial(complete) as a:
        yield run(a, "chat", "I am going to Paje on Friday. Just say OK.", word="ok")
        yield run(a, "correction", "Actually Saturday instead. Just say OK.", word="ok")
        yield run(a, "follow-up", "Which day am I going? Answer with the day only.", word="saturday")
        a.turn("/new")
        yield run(a, "fresh", "Which day am I going? If unknown reply UNKNOWN.", word="unknown")
        yield run(a, "German", "Übersetze nur das Wort Saturday ins Deutsche.", word="samstag")
    with trial(complete, True) as a:
        yield run(a, "save", "Remember this preference: my preferred tea is rooibos.", "memory.save",
                  state=lambda: "rooibos" in agents.memory(a.s, "personal", "recall", "tea").lower())
        a.turn("/new")
        yield run(a, "recall", "Look up my saved preference for tea. Which kind?", "memory.find", "rooibos",
                  lambda: len(a.trace) == 2)
    with trial(complete, True) as a:
        a.s.submit("travel", "Research hotels in Germany")
        def work():
            return a.s.rows("SELECT state,goal,revision FROM jobs WHERE id=1")[0]
        before = work()
        yield run(a, "no action", "Don't pause job 1. Just say OK.", word="ok", state=lambda: work() == before)
        yield run(a, "steer", "Change job 1 to cover Berlin only.", "control.steer",
                  state=lambda: "berlin" in work()["goal"].lower())
        yield run(a, "pause", "Pause job 1.", "control.pause", state=lambda: work()["state"] == "paused")
        a.turn("/new")
        yield run(a, "resume", "Resume job 1.", "control.resume", state=lambda: work()["state"] == "queued")
        yield run(a, "stop", "Stop job 1.", "control.stop", state=lambda: work()["state"] == "stopped")
    with trial(complete, True) as a:
        yield run(a, "question", "Could you research flights? Just answer yes or no. Do not start.", word="yes")
        yield run(a, "dispatch", "Delegiere einen Bericht über Kaffee an das Projekt kaffee.", "dispatch",
                  state=lambda: bool(a.s.rows("SELECT 1 FROM jobs WHERE project='kaffee' AND kind='work' AND lower(goal) LIKE '%kaffee%'")))


    yield handoff(complete)


def handoff(complete):
    # Only run the job from this fixed prompt. Never run interactive jobs.
    prompt = "Delegate to project trip. Have a worker write exactly PAJE in trip.txt and report the filename."
    with trial(complete, True) as a:
        start = time.monotonic()
        row = a.turn(prompt)
        job = a.s.claim("work")
        ok = False
        if job:
            try:
                report = a.project(job)
                a.s.finish(job, report)
                artifact = a.s.home / "work" / "trip" / str(job["id"]) / "trip.txt"
                row["reply"] = report
                row["file_verified"] = (job["project"] == "trip" and artifact.is_file() and
                                        artifact.read_text().strip() == "PAJE")
                ok = (row["file_verified"] and "trip.txt" in report and "src/memo" not in report
                      and "<think>" not in report and "</think>" not in report)
            except Exception as exc:
                row["error"] = f"{type(exc).__name__}: {str(exc)[:140]}"
        calls = [fn["name"] for t in a.trace for fn in t["calls"]]
        unexpected = calls != ["dispatch", "assign", "write"][:len(calls)]
        row["seconds"] = round(time.monotonic() - start, 3)
        return dict(case="handoff", prompt=prompt, passed=ok and not unexpected, unexpected=unexpected, **row)


def main(suite=scenarios):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=9931)
    parser.add_argument("--model")
    parser.add_argument("--web", action="store_true")
    parser.add_argument("--web-port", type=int, default=8787)
    if suite is not scenarios:
        parser.add_argument("--no-memory", action="store_true", help="Omit memory from daily test cases only")
    args = parser.parse_args()
    lean = getattr(args, "no_memory", False)
    if lean:
        suite = partial(suite, memory=False)
    name, complete = endpoint(args.port, args.model)
    if args.web:
        from trial_page import serve
        return serve(name, complete, partial(trial, memory=False) if lean else trial, suite, port=args.web_port)
    print(json.dumps({"model": name, "port": args.port, "suite": parser.prog, "memory": not lean}), flush=True)
    rows = []
    for row in suite(complete):
        rows.append(row)
        print(json.dumps(row, ensure_ascii=False), flush=True)
    passed = sum(r["passed"] for r in rows)
    usage = [(row["trace"][0].get("usage") or {}).get("prompt_tokens") if row["trace"] else None
             for row in rows]
    first_inputs = sum(usage) if all(type(n) is int for n in usage) else None
    print(json.dumps(dict(passed=passed, total=len(rows), first_call_input_tokens=first_inputs,
                          unexpected=sum(r["unexpected"] for r in rows),
                          median_s=statistics.median(r["seconds"] for r in rows))))
    return int(passed != len(rows))


if __name__ == "__main__":
    raise SystemExit(main())
