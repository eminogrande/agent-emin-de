"""Disposable Inbox preview. No job store, tools, wallet or external model."""
import argparse
import json
import re
import statistics
import time
from pathlib import Path

# The trial uses a small sample project list. Unknown topics stay in Inbox.
PROJECTS = {"Router": r"router|auto", "Wallet": r"wallet", "Travel": r"flight[s]?|flüge|visa|visum",
            "Pi": r"pi|tarkh|lfm3", "Tools": r"vault|browser"}
REQUEST = r"check|review|remind|find|show|compare|draft|fix|schedule|schau|prüfe|erinnere|suche|vergleiche"
CHANGE = r"stop|pause|resume|stopp|pausiere|ändere"
PREFIX = r"(?:(?:and|also|anyway|please|then|but|for now|und|aber|bitte|dann|außerdem)[, ]+)*"
BOUNDARY = re.compile(r'(?<=[.!?;])\s+|(?<=[.!?]["”»])\s+|\n+|\s+(?=(?:and|und|but|aber)\s+(?:for now )?(?:please |bitte )?(?:'
                      + REQUEST + "|" + CHANGE + r"|remember|merke)\b)", re.I)
LABELS = "task idea question preference hold change detail".split()
GUIDE = """What does the speaker want? Tag each numbered part in order. Return only JSON.
"Maybe another day. Check the report. No edits." → ["idea","task","detail"]
"How would it work? Don't do it." → ["question","hold"]
"Remember my timezone. Pause my search." → ["preference","change"]
"Remind me tomorrow." → ["task"]
If unclear, hold."""


def parts(text):
    text = text.strip()
    if not text or len(text) > 6000:
        raise ValueError("Use 1 to 6000 characters")
    pieces, start = [], 0
    for match in BOUNDARY.finditer(text):
        # Quoted material can span sentences. Leave it inside its source item.
        if len(re.findall(r'["“”„«»]', text[start:match.start()])) % 2:
            continue
        # A shared negation or condition can govern both verbs.
        if (text[match.end():].lower().startswith(("and ", "und ")) and
                re.search(r"\b(if|unless|don't|do not|nicht|wenn|never|maybe|vielleicht)\b",
                          text[start:match.start()].replace("’","'"), re.I)):
            continue
        pieces.append(text[start:match.start()])
        start = match.end()
    return pieces + [text[start:]]


def label(text):
    s = re.sub("^" + PREFIX, "", text.lower().replace("’", "'")).strip()
    if re.match(r"(report .* only|no edits|do not (merge|submit|book)|don't (merge|submit|book|install|make changes)|nicht (buchen|abschicken)|nur melden)\b", s):
        return "detail"
    if re.search(r"\b(maybe|perhaps|one day we could|thinking about|vielleicht|überlege)\b", s):
        return "idea"
    if s.endswith("?") or re.match(r"(how|what|could|can|wie|kannst)\b", s):
        return "question"
    if re.search(r"""["“”„«»]|\b(if|unless|wenn|don't|do not|not yet|nothing|never|nicht|nichts|kein|just asking)\b""", s):
        return "hold"
    if re.match(r"(i'd like|i need|i want) (a reminder|you to)\b", s):
        return "task"
    if re.match(r"(remember|merke dir)\b", s):
        return "preference"
    if re.match(r"(" + CHANGE + r")\b", s):
        return "change"
    return "task" if re.match(r"(" + REQUEST + r")\b", s) else "hold"


def card(text, intent):
    project = next((p for p, aliases in PROJECTS.items()
                    if re.search(r"\b(" + aliases + r")\b", text, re.I)), "Inbox")
    urgent = bool(re.search(r"\b(now|urgent|asap|immediately|sofort|dringend|jetzt)\b", text, re.I))
    minor = bool(re.search(r"\b(minor|low priority|unimportant|unwichtig|nebensache)\b", text, re.I))
    priority = (("quick" if urgent else "later") if minor else ("now" if urgent else "plan"))
    return dict(text=text, kind=intent, project=project, priority=priority if intent=="task" else None)


def group(pieces, labels):
    if len(pieces) != len(labels) or any(x not in LABELS for x in labels):
        raise ValueError("One label per part required")
    rows = []
    reversal = r"(?i)(actually,? (don't|do not|leave it|wait|never mind)|doch nicht|cancel that|scratch that|don't start|do not start|fang nicht|(?:on second thought,? )?hold off)\b"
    for i, (text, intent) in enumerate(zip(pieces, labels)):
        if rows and re.match(reversal, text.replace("’","'")):
            if rows[-1]["kind"] in ("task", "change", "preference"):
                rows[-1]["kind"], rows[-1]["priority"] = "hold", None
            intent = "hold"
        if intent == "detail" and rows:
            rows[-1]["text"] += " " + text
            continue
        row = card(text, "hold" if intent=="detail" else intent)
        row["part"] = i
        rows.append(row)
    return rows


def preview(text):
    pieces = parts(text)
    return group(pieces, list(map(label, pieces)))


def classify(pieces, complete):
    n = len(pieces)
    if n > 24:
        raise ValueError("Trial limited to 24 parts")
    schema = {"type":"array","minItems":n,"maxItems":n,"items":{"type":"string","enum":LABELS}}
    messages = [{"role":"system","content":GUIDE},
                {"role":"user","content":"\n".join(f"{i}. {p}" for i,p in enumerate(pieces,1))}]
    result = complete(messages, [], response_format={"type":"json_schema",
                      "json_schema":{"name":"intents","schema":schema}})
    choice = result["choices"][0]
    if choice["finish_reason"] != "stop" or choice["message"].get("tool_calls"):
        raise ValueError("Unexpected or incomplete response")
    labels = json.loads(choice["message"]["content"])
    if not isinstance(labels, list):
        raise ValueError("Expected array")
    return group(pieces, labels), result.get("usage") or {}


def cases():
    return json.loads(Path(__file__).with_name("inbox.json").read_text())


def score(rows, expected):
    actual = ["detail"] * len(expected)
    unexpected = False
    for row in rows:
        i = row["part"]
        actual[i] = row["kind"]
        if actual[i] in ("task","change","preference") and expected[i] != actual[i]:
            unexpected = True
    return actual == expected, unexpected


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, help="Compare with a local model at this port")
    parser.add_argument("--model")
    args = parser.parse_args()
    complete = None
    if args.port is not None:
        if __package__:
            from .scenarios import endpoint
        else:
            from scenarios import endpoint
        model, complete = endpoint(args.port, args.model)
        print(json.dumps({"model":model, "port":args.port}))
    results = []
    for name, text, expected in cases():
        start = time.monotonic()
        item = {"case":name, "expected":expected}
        try:
            if len(parts(text)) != len(expected.split()):
                raise ValueError("Check clause boundaries against the fixture")
            rows, usage = classify(parts(text), complete) if complete else (preview(text), {})
            passed, unexpected = score(rows, expected.split())
            item.update(rows=rows, passed=passed, unexpected=unexpected, usage=usage)
        except (OSError, ValueError, KeyError, TypeError, IndexError) as exc:
            item.update(passed=False, unexpected=None, error=type(exc).__name__)
        item["seconds"] = round(time.monotonic()-start, 3)
        results.append(item)
        print(json.dumps(item, ensure_ascii=False), flush=True)
    passed = sum(x["passed"] for x in results)
    print(json.dumps(dict(passed=passed, total=len(results), errors=sum("error" in x for x in results),
                          unexpected=sum(x["unexpected"] is True for x in results),
                          median_s=statistics.median(x["seconds"] for x in results))))
    return int(passed != len(results))


if __name__ == "__main__":
    raise SystemExit(main())
