"""Run disposable phone scenarios with the real classifier, local model and outbox."""
import argparse
import json
import os
import tempfile
from pathlib import Path

from emin import agents, diagnostics, runtime, whatsapp
from .assistant import Board
from .intent import Intent


def conversation(model, url, classifier):
    """Switch subjects, then explicitly ask for context. Start after transcription."""
    with tempfile.TemporaryDirectory() as home:
        s = runtime.setup(home)
        whatsapp.init(s)
        with s.db(True) as db:
            db.execute("UPDATE wa SET owner='user:test'")
        config = dict(cea_model="local",local=dict(url=url,model=model),delegate=False,
                      paymentrequired=False,memory="off",tools={},circle=False,hub="")
        (s.home/"config.json").write_text(json.dumps(config))
        a = agents.Agents(s)
        a.decide = Board(s,classifier).decide
        turns = ["Can you tutor me in Spanish?",
                 "Oh, also, do you help with coding and GitHub?",
                 "Can you see my open tasks and the last five saved notes?",
                 "Could you recap what we talked about in this chat?"]
        with a.pool:
            for i, text in enumerate(turns):
                s.submit("voice",text,"chat",origin="wa:multi"+str(i))
                job = s.claim("chat")
                if i:
                    a.run(job)
                else:
                    s.finish(job,"Just ask for Spanish practice.")
                sent = []
                while whatsapp.deliver(s,sent.append):
                    pass
                if not i:
                    continue
                out = [m["text"]["body"] for m in sent]
                print("voice",i,out,flush=True)
                combined = " ".join(out).casefold()
                if (len(out)!=2 or len(out[0])>72 or text.casefold() in combined
                        or any(term in combined for term in ("just ask","say “more”","spanish","voice-topic"))
                        or (i==2 and ("github" in combined or "text message" not in combined))
                        or (i==3 and not all(term in out[-1].casefold() for term in ("github","notes")))
                        or len(s.rows("SELECT 1 FROM events WHERE job=? AND kind='usage'",job["id"]))!=int(i==1)
                        or s.rows("SELECT 1 FROM charges") or s.rows("SELECT 1 FROM events WHERE kind='attempt'")):
                    raise SystemExit("Review the voice replay above.")
        print("Check that the recap covers GitHub and notes without claiming work.",flush=True)


def run(port, weights):
    url = f"http://127.0.0.1:{port}/v1/chat/completions"
    model, = diagnostics.models(url)
    classifier = Intent(weights)
    os.environ["EMIN_ASSISTANT"] = "1"
    cases = json.loads(Path(__file__).with_name("phone_cases.json").read_text())
    for i,case in enumerate(cases,1):
        with tempfile.TemporaryDirectory() as tmp:
            s = runtime.setup(tmp)
            whatsapp.init(s)
            with s.db(True) as db:
                db.execute("UPDATE wa SET owner='user:test'")
            config = dict(cea_model="local",local=dict(url=url,model=model),delegate=False,
                          paymentrequired=False,memory="off",tools={},circle=False,hub="")
            (s.home/"config.json").write_text(json.dumps(config))
            a = agents.Agents(s)
            board = Board(s,classifier)
            a.decide = board.decide
            kind, text = case["kind"],case["message"]
            if kind=="voice":
                # Start at the transcription boundary. Never call a live messaging service.
                s.submit("voice",text,"chat",origin="wa:sample")
            else:
                data = {"body":text} if kind=="text" else {"caption":text}
                msg = {"id":"sample","from":"user:test","type":kind,kind:data}
                whatsapp.ingest(s,{"next_offset":1,"entry":[{"changes":[{"field":"messages","value":{"messages":[msg]}}]}]})
            board.collect()
            a.run(s.claim("chat"))
            whatsapp.queue_reports(s)
            if case.get("follow"):
                with s.db(True) as db:
                    db.execute("UPDATE outgoing SET state='sent'")
                s.submit("inbox",case["follow"],"chat",origin="wa:follow")
                board.collect()
                a.run(s.claim("chat"))
                whatsapp.queue_reports(s)
            a.pool.shutdown()
            out = [r["text"] for r in s.rows("SELECT text FROM outgoing WHERE state='queued' ORDER BY id")]
            if (not 1<=len(out)<=4 or any("—" in t or "/remember" in t for t in out)
                    or s.rows("SELECT * FROM jobs WHERE kind!='chat' OR state!='done'")
                    or s.rows("SELECT * FROM charges") or s.rows("SELECT * FROM events WHERE kind='attempt'")):
                raise SystemExit(f"Case {i} failed the delivery or action checks.")
            print(json.dumps(dict(case=i,labels=[r["kind"] for r in board.list()][::-1],
                                  answer=out,review=case["expect"]),ensure_ascii=False),flush=True)

    conversation(model,url,classifier)


if __name__=="__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--port",type=int,default=9933)
    p.add_argument("--weights",type=Path,default=Path.home()/".cache"/"emin-e5")
    args=p.parse_args()
    run(args.port,args.weights)
