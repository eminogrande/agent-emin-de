"""Run a disposable evening, restart, morning and quiet day. No messaging credentials."""
import argparse
import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

from emin import agents, checkins, diagnostics, runtime, whatsapp
from .assistant import Board
from .intent import Intent


def run(port, weights):
    url = f"http://127.0.0.1:{port}/v1/chat/completions"
    model, = diagnostics.models(url)
    with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ,EMIN_ASSISTANT="1"):
        s = runtime.setup(tmp)
        (s.home/"config.json").write_text(json.dumps(dict(cea_model="local",local=dict(url=url,model=model),
            delegate=False,paymentrequired=False,memory="off",tools={},hub="",circle=False)))
        whatsapp.init(s)
        board = Board(s,Intent(weights))
        a = agents.Agents(s)

        def turn(hour, text=None, day=14):
            now = datetime(2026,12,day,hour,tzinfo=timezone.utc).timestamp()
            with patch("time.time",return_value=now):
                if text:
                    msg = dict(id=text,type="text",text=dict(body=text),**{"from":"user:demo"})
                    whatsapp.ingest(s,{"next_offset":1,"entry":[{"changes":[
                        {"field":"messages","value":{"messages":[msg]}}]}]})
                    board.collect()
                    if job:=s.claim("chat"):
                        a.run(job)
                checkins.tick(s)
                sent = []
                while whatsapp.deliver(s,sent.append):
                    pass
                lines = [m["text"]["body"] for m in sent]
                assert len(lines)<=4 and not s.rows("SELECT * FROM charges")
                print(text or f"day {day} UTC {hour}",lines,flush=True)
                return " ".join(lines)

        with a.pool:
            turn(19,"check-ins in UTC",13)
            assert "tomorrow" in turn(20,day=13)
            turn(21,"diary: private journal example",13)
            turn(21,"tomorrow: call Lina about the train",13)
            turn(21,"Review the blog draft.",13)
            item = board.list()[0]
            board.edit(dict(item,op="teach",kind="task",project="Blog",priority="now"))
            s = runtime.setup(tmp)
            whatsapp.init(s)
            morning = turn(8)
            assert "Lina" in morning and "blog" in morning and "private" not in morning
            assert not turn(8)
            assert "lina" in turn(8,"Who did I want to call?").casefold()
            turn(8,"Check the train tickets.")
            item = board.list()[0]
            board.edit(dict(item,op="teach",kind="task",project="Travel",priority="now"))
            turn(8,"what is 2 plus 2?")
            turn(8,"what is the capital of France?")
            assert not turn(17)
            assert not turn(18)
            assert not turn(19)
            assert "train tickets" in turn(19,"hey, where did we leave off?").casefold()
            assert "paused" in turn(19,"pause check-ins")
            assert not turn(20)
            turn(21,"resume return check-ins")
            unrelated = turn(7,"what is the capital of Italy?",15).casefold()
            assert "rome" in unrelated and "train" not in unrelated
            greeting = turn(17,"hey",15).casefold()
            assert "ticket" in greeting
            assert not s.rows("SELECT * FROM jobs WHERE kind!='chat' OR state!='done'")


if __name__=="__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--port",type=int,default=9933)
    p.add_argument("--weights",type=Path,default=Path.home()/".cache"/"emin-e5")
    args=p.parse_args()
    run(args.port,args.weights)
