"""Measure local conversation in a temporary outbox. No WhatsApp connection."""
import argparse
import json
import statistics
import tempfile
from pathlib import Path

from emin import agents, diagnostics, runtime, whatsapp

MESSAGES = [
"I want to build an AI assistant for everyday life that is always there. I have so many ideas, where should I actually start?",
"Should we use local models or the router when there are 20 tasks? What's your take?",
"Warum ist meine Antwort jetzt so lang? Ich will es ganz kurz.",
"Brainstorm ideas for a weekend on Zanzibar. We like cycling, quiet beaches and local food. Where would you start?",
"Tell me everything you know about memory for an autonomous agent, embeddings, decision making, tool use, latency, context and task planning.",
"Ich will die Reise planen, aber noch nichts buchen. Wo fangen wir an?"
]


def run(port):
    url = f"http://127.0.0.1:{port}/v1/chat/completions"
    models = diagnostics.models(url)
    if len(models)!=1:
        raise SystemExit("Expected exactly one local model.")
    counts = []
    for i, question in enumerate(MESSAGES,1):
        with tempfile.TemporaryDirectory() as home:
            store = runtime.setup(home)
            whatsapp.init(store)
            cfg = dict(cea_model="local", local={"url":url,"model":models[0]}, memory="off",
                       paymentrequired=False, delegate=False)
            (Path(home)/"config.json").write_text(json.dumps(cfg))
            agent = agents.Agents(store)
            agent.assistant = False  # Isolate style. Inbox classification has its own test.
            with agent.pool:
                store.submit("inbox",question,"chat",origin="wa:trial")
                agent.run(store.claim("chat"))
            whatsapp.queue_reports(store)
            out = [r["text"] for r in store.rows("SELECT text FROM outgoing ORDER BY id")]
            calls = store.rows("SELECT text FROM events WHERE kind='usage'")
            if (len(calls)!=1 or not 1<=len(out)<=4 or max(map(len,out))>120
                    or store.rows("SELECT 1 FROM jobs WHERE state!='done'")
                    or store.rows("SELECT 1 FROM charges")):
                raise SystemExit(f"Case {i} failed. Check local model and outbox.")
            row = json.loads(calls[0]["text"])
            print(json.dumps(dict(reply=out,case=i,bubbles=len(out),chars=sum(map(len,out)),**row)),flush=True)
            if row["output"]:
                counts.append(row["output"])
    if len(counts)==len(MESSAGES):
        print("Median output tokens",statistics.median(counts))


if __name__=="__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--port",type=int,default=9933)
    run(parser.parse_args().port)
