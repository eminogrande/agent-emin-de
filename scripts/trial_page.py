"""Optional loopback UI. Only the disposable practice session accepts messages."""
import json
from contextlib import ExitStack
from http.server import BaseHTTPRequestHandler, HTTPServer

HOST = "127.0.0.1:8787"
PAGE = """<!doctype html><html lang=en><meta charset=utf-8>
<meta name=viewport content="width=device-width,initial-scale=1"><title>Pi trial</title>
<style>
body{font:16px/1.5 system-ui;margin:6vh auto;padding:0 16px;max-width:680px;color:#162d35;background:#f6f8f6}
h1{margin:0}small{overflow-wrap:anywhere}pre{white-space:pre-wrap;overflow-wrap:anywhere;font:inherit}
button,input,select{font:inherit;border:1px solid #a2b7ad;background:white;border-radius:10px;padding:9px;min-width:0}
button{cursor:pointer;color:#fff;background:#105954}button:disabled{opacity:.5}input{flex:1}
form,section{display:flex;gap:6px;flex-wrap:wrap;margin:14px 0}
article{background:white;padding:10px 16px;border-radius:12px;margin:8px 0;overflow-wrap:anywhere}
summary{cursor:pointer}article pre{font:13px monospace}
</style>
<h1>Pi trial</h1><small id=model></small>
<p>Private practice. Only test notes and jobs can change. Only the fixed handoff test runs a worker. No WhatsApp or payments.</p>
<section><select aria-label="Mode" id=mode><option value=chat>Chat only</option>
<option value=tools>Practice with tools</option></select><button id=fresh>New chat</button>
<button id=wipe>Erase trial</button><button id=run>Run scenarios</button></section>
<small>New chat keeps practice notes and jobs. Scenarios run separately. Reload clears only the display.</small>
<div id=log></div><div role=status id=status></div>
<form><input id=msg aria-label="Message" required maxlength=1000 placeholder="Try a message">
<button>Send</button></form>
<script>
const el=id=>document.getElementById(id);
function add(text,detail){
 const card=document.createElement('article');card.textContent=text;
 if(detail){const d=document.createElement('details'),s=document.createElement('summary'),p=document.createElement('pre');
 s.textContent='Details';p.textContent=JSON.stringify(detail,null,2);d.append(s,p);card.append(d)}
 el('log').append(card);el('status').scrollIntoView({block:'center'})
}
async function send(op,text=''){
 document.querySelectorAll('button,select,input').forEach(x=>x.disabled=true);
 el('status').textContent='Working…';
 try{
 const r=await fetch('/trial',{method:'POST',headers:{'Content-Type':'application/json'},
 body:JSON.stringify({op,text,mode:el('mode').value})});
 if(!r.ok)throw Error(r.status);
 if(op==='wipe'||text==='/new')el('log').replaceChildren();
 let buf='',count=0,passed=0,bad=0;
 const reader=r.body.pipeThrough(new TextDecoderStream()).getReader();
 while(true){
 const {value,done}=await reader.read();if(done)break;
 buf+=value;const lines=buf.split('\\n');buf=lines.pop();
 for(const line of lines){
 const row=JSON.parse(line);
 if(row.model){el('model').textContent=row.model;continue}
 if(row.case){count++;passed+=Number(row.passed);bad+=Number(row.unexpected)}
 const title=row.case?((row.passed?'✓ ':'✗ ')+row.case+' · '):'';
 add(title+(row.error||row.reply||'')+(row.seconds!=null?' · '+row.seconds+' s':''),row.trace?row:null)
 }}
 if(count)add(passed+' / '+count+' passed · '+bad+' unexpected calls');
 }catch(e){add('Trial unavailable. Check the local server.')}
 finally{el('status').textContent='';document.querySelectorAll('button,select,input').forEach(x=>x.disabled=false);el('msg').focus()}
}
document.querySelector('form').onsubmit=e=>{e.preventDefault();const t=el('msg').value.trim();if(t){add(t);el('msg').value='';send('chat',t)}};
el('fresh').onclick=()=>send('chat','/new');el('wipe').onclick=()=>send('wipe');
el('run').onclick=()=>send('run');send('info');
</script></html>"""


def serve(name, complete, trial, scenarios):
    with ExitStack() as stack:
        session = stack.enter_context(trial(complete))

        class Handler(BaseHTTPRequestHandler):
            def headers_for(self, content):
                self.send_response(200)
                self.send_header("Content-Type", content + "; charset=utf-8")
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'; "
                                 "script-src 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'")
                self.end_headers()

            def do_GET(self):
                if self.path != "/" or self.headers.get("Host") != HOST:
                    return self.send_error(404)
                self.headers_for("text/html")
                self.wfile.write(PAGE.encode())

            def do_POST(self):
                nonlocal session
                if (self.path != "/trial" or self.headers.get("Host") != HOST or
                        self.headers.get("Origin") != "http://" + HOST or
                        self.headers.get_content_type() != "application/json"):
                    return self.send_error(403)
                try:
                    size = int(self.headers["Content-Length"])
                    if not 0 < size <= 8192:
                        raise ValueError()
                    data = json.loads(self.rfile.read(size))
                    op, text, mode = data["op"], data["text"], data["mode"]
                    if (op not in ("chat", "wipe", "info", "run") or mode not in ("chat", "tools")
                            or not isinstance(text, str) or (op == "chat" and not text.strip())):
                        raise ValueError()
                except (TypeError, ValueError, KeyError):
                    return self.send_error(400)
                self.headers_for("application/x-ndjson")
                if op == "wipe":
                    stack.close()
                    session = stack.enter_context(trial(complete))
                    rows = [{"reply": "Trial erased."}]
                elif op == "chat":
                    session.cfg["cea_model"] = "local" if mode == "chat" else "auto"
                    rows = [session.turn(text)]
                elif op == "run":
                    rows = scenarios(complete)
                else:
                    rows = [{"model": name}]
                for row in rows:
                    self.wfile.write((json.dumps(row) + "\n").encode())

        with HTTPServer(("127.0.0.1", 8787), Handler) as server:
            print(f"{name} · http://{HOST} · Ctrl+C to clear trial state", flush=True)
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                pass
