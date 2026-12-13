"""One continuous private rehearsal after transcription. Never contact WhatsApp."""
import argparse
import json
import os
import tempfile
from pathlib import Path

from emin import agents, diagnostics, runtime, whatsapp
from .assistant import Board
from .intent import Intent

TURNS = [
    ("voice", "Can you install tools?"),
    ("voice", "Do you have a list of tools? Can you do a web search for example?"),
    ("text", "can you use iban.paymentrequired.com tool?"),
    ("text", "can you install that tool please"),
    ("text", "what can it do?"),
    ("voice", "Compare trains to Berlin on Friday and draft a note to Nina. Don't book or send anything."),
    ("voice", "Actually Saturday, not Friday. Just the draft for now. Don't send it."),
    ("text", "Which day did I say?"),
    ("voice", "Oh, also, do you help with coding and GitHub?"),
    ("voice", "Can you see my open tasks and the last five saved notes?"),
    ("voice", "Could you recap what we talked about in this chat?"),
    ("voice", "Was ist die Hauptstadt von Frankreich?"),
    ("text", "start a new chat"),
    ("text", "can you install that tool please"),
]


def run(port, weights):
    url=f"http://127.0.0.1:{port}/v1/chat/completions"
    model,=diagnostics.models(url)
    os.environ["EMIN_ASSISTANT"]="1"
    with tempfile.TemporaryDirectory() as tmp:
        s=runtime.setup(tmp)
        (s.home/"config.json").write_text(json.dumps(dict(cea_model="local",local=dict(url=url,model=model),
            delegate=False,paymentrequired=False,memory="off",tools={},hub="",circle=False)))
        whatsapp.init(s)
        with s.db(True) as db:
            db.execute("UPDATE wa SET owner='user:demo'")
        board=Board(s,Intent(weights))
        a=agents.Agents(s)
        a.decide=board.decide
        with a.pool:
            for i,(kind,text) in enumerate(TURNS,1):
                if kind=="voice":
                    s.submit("voice",text,"chat",origin="wa:spoken"+str(i))
                else:
                    m={"id":str(i),"from":"user:demo","type":"text","text":{"body":text}}
                    whatsapp.ingest(s,{"next_offset":i,"entry":[{"changes":[{"field":"messages","value":{"messages":[m]}}]}]})
                board.collect()
                if job:=s.claim("chat"):
                    a.run(job)
                sent=[]
                while whatsapp.deliver(s,sent.append):
                    pass
                out=[m["text"]["body"] for m in sent]
                print(i,kind,text,out,flush=True)
                if (not 1<=len(out)<=3+(kind=="voice") or s.rows("SELECT 1 FROM charges")
                    or s.rows("SELECT 1 FROM jobs WHERE kind!='chat' OR state!='done'")
                    or s.rows("SELECT 1 FROM events WHERE kind IN ('attempt','tool')")):
                    raise SystemExit("Unexpected action or delivery failure")
        print("Review meaning, holds and corrections separately. No actions or charges.")


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--port",type=int,default=9933)
    p.add_argument("--weights",type=Path,default=Path.home()/".cache"/"emin-e5")
    args=p.parse_args()
    run(args.port,args.weights)
