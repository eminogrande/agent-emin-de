"""Small, local observations. Never record prompts, tool arguments or provider headers."""
import json
import math
import re

FINISH_REASONS = ("stop", "length", "tool_calls", "content_filter")


def number(value):
    return type(value) in (int, float) and 0 < value < 1e12 and math.isfinite(value)


def reason(result):
    """First-choice finish reason, only when it is a known provider value."""
    choices = result.get("choices")
    choice = choices[0] if isinstance(choices, list) and choices else None
    value = choice.get("finish_reason") if isinstance(choice, dict) else None
    return value if value in FINISH_REASONS else None


def call(store, job, route, requested, result, elapsed):
    if not job or "id" not in job:
        return
    result = result if isinstance(result, dict) else {}
    usage, timings = result.get("usage"), result.get("timings")
    usage = usage if isinstance(usage, dict) else {}
    timings = timings if isinstance(timings, dict) else {}
    model = requested if route=="local" else result.get("model")
    if not isinstance(model,str) or not re.fullmatch(r"[\w./:+-]{1,90}",model):
        model = None
    row = {"route":route, "model":model, "ms":round(elapsed*1000),
           "input":usage.get("prompt_tokens"), "output":usage.get("completion_tokens"),
           "cached":(usage.get("prompt_tokens_details") or {}).get("cached_tokens")
           if isinstance(usage.get("prompt_tokens_details"),dict) else None,
           "speed":timings.get("predicted_per_second"),
           "finish_reason":reason(result) if route=="local" else None}
    for key in ("input","output","cached","speed"):
        if not number(row[key]):
            row[key] = None
    store.log(job,"usage",json.dumps(row))


def footer(db, job):
    events = db.execute("SELECT kind,text FROM events WHERE job=? ORDER BY id",(job,)).fetchall()
    calls = [json.loads(r[1]) for r in events if r[0]=="usage"]
    parts = []
    if calls:
        row = calls[-1]
        parts.append(" → ".join(dict.fromkeys(c["route"] for c in calls)))
        if row["model"]:
            parts.append(row["model"])
        if all(c["input"] and c["output"] for c in calls):
            parts.append(f"{sum(c['input'] for c in calls)} in / {sum(c['output'] for c in calls)} out")
        parts.append(f"{sum(c['ms'] for c in calls)/1000:.2f}s")
        if row["speed"]:
            parts.append(f"{row['speed']:.1f} tok/s")
    else:
        parts.append("Pi")
    for event in events:
        if event[0]=="sort":
            parts.append(event[1])
    attempts = sum(r[0]=="attempt" for r in events)
    errors = sum(r[0]=="failed-tool" for r in events)
    if attempts:
        parts.append(f"{attempts} tool{'s' if attempts != 1 else ''} · {errors} failed")
    if any(r[0]=="paused" for r in events):
        parts.append("paused")
    return "\n\n" + " · ".join(parts)


def review(db):
    """Aggregate recent WhatsApp conversations without displaying private text."""
    from collections import Counter
    from statistics import median
    jobs = db.execute("""SELECT id FROM jobs WHERE kind='chat' AND origin LIKE 'wa:%'
                         ORDER BY id DESC LIMIT 100""").fetchall()
    totals, routes, durations, reasons = Counter(), Counter(), [], Counter()
    for (job,) in jobs:
        rows = db.execute("""SELECT kind,CASE WHEN kind='usage' THEN text END FROM events
                             WHERE job=?""",(job,)).fetchall()
        counts = Counter(k for k,_ in rows)
        calls = [json.loads(t) for k,t in rows if k=="usage"]
        for c in calls:
            routes[c["route"]] += 1
            if c["route"] == "local" and c.get("finish_reason") in FINISH_REASONS:
                reasons[c["finish_reason"]] += 1
            if c["input"] and c["output"]:
                totals.update({"input":c["input"], "output":c["output"], "metered_calls":1})
        if calls:
            durations.append(sum(c["ms"] for c in calls))
        for k in ("attempt","failed-tool","feedback","unverified","paused"):
            totals[k] += counts[k]
        if len(calls)>1:
            totals["multi_call_turns"] += 1
    return dict(turns=len(jobs), calls=routes, counts=totals, finish_reasons=reasons,
                median_model_ms=median(durations) if durations else None)


if __name__=="__main__":
    import sqlite3
    from pathlib import Path
    path = Path.home()/".emin"/"state.db"
    with sqlite3.connect(path.as_uri()+"?mode=ro",uri=True) as db:
        print(json.dumps(review(db),indent=2))
