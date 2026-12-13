"""Local E5 features and a small ridge classifier. Only explicit labels teach it."""
import hashlib
import json
import os
from pathlib import Path

from . import inbox

HERE = Path(__file__).parent
REV = "761b726dd34fb83930e26aab4e9ac3899aa1fa78"
FILES = {"onnx/model_quantized.onnx":"f80102d3f2a1229f387d3c81909990d8945513e347b0eab049f7de3c6f98c193",
         "tokenizer.json":"0b44a9d7b51c3c62626640cda0e2c2f70fdacdc25bbbd68038369d14ebdf4c39"}


def weights(folder, download=False):
    for name, sha in FILES.items():
        path = folder / Path(name).name
        if download and not path.exists():
            from urllib.request import urlopen
            from shutil import copyfileobj
            folder.mkdir(mode=0o700, parents=True, exist_ok=True)
            with urlopen(f"https://huggingface.co/Xenova/multilingual-e5-small/resolve/{REV}/{name}",
                         timeout=180) as src, path.with_suffix(".part").open("wb") as out:
                copyfileobj(src, out)
            path = path.with_suffix(".part")
        with path.open("rb") as f:
            h = hashlib.sha256()
            for block in iter(lambda: f.read(1024*1024), b""):
                h.update(block)
        if h.hexdigest() != sha:
            raise ValueError(f"Invalid {name} checksum")
        if path.suffix == ".part":
            path.replace(folder / Path(name).name)


def examples():
    for _, text, expected in inbox.cases():
        yield from zip(inbox.parts(text), expected.split(), strict=True)
    for group in (HERE/"intent-seed.txt").read_text().strip().split("\n\n"):
        label, *texts = group.splitlines()
        for text in texts:
            yield text, label


class Intent:
    def __init__(self, folder):
        os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
        import onnxruntime as ort
        ort.disable_telemetry_events()
        import numpy as np
        from tokenizers import Tokenizer
        weights(folder)
        self.np = np
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = 2
        opts.inter_op_num_threads = 1
        self.model = ort.InferenceSession(str(folder/"model_quantized.onnx"), opts,
                                          providers=["CPUExecutionProvider"])
        self.tokenizer = Tokenizer.from_file(str(folder/"tokenizer.json"))
        self.tokenizer.enable_truncation(max_length=256)
        self.base = [(self.embed(t), y) for t, y in examples()]
        self.fit([])

    def embed(self, text):
        np = self.np
        tokens = self.tokenizer.encode("query: " + text)
        fields = {"input_ids":tokens.ids, "attention_mask":tokens.attention_mask,
                  "token_type_ids":tokens.type_ids}
        data = {f.name:np.array([fields[f.name]], dtype=np.int64) for f in self.model.get_inputs()}
        vec = self.model.run(None, data)[0][0].mean(axis=0)
        return vec / np.linalg.norm(vec)

    def fit(self, corrections):
        np = self.np
        extra = {text.casefold():(self.embed(text), label) for text,label in corrections}
        X, labels = zip(*(self.base + list(extra.values())))
        X = np.stack(X)
        Y = np.eye(len(inbox.LABELS))[[inbox.LABELS.index(y) for y in labels]]
        # Owner labels carry more weight. An exact correction always wins.
        w = np.ones((len(X), 1))
        w[len(self.base):] = 6
        self.coef = np.linalg.solve(X.T @ (w * X) + .1*np.eye(X.shape[1]), X.T @ (w * Y))
        self.known = {t.casefold():y for t,y in examples()}
        self.known.update({t:y for t,(_,y) in extra.items()})

    def label(self, text):
        if text.casefold() in self.known:
            return self.known[text.casefold()]
        scores = self.embed(text) @ self.coef
        return inbox.LABELS[int(scores.argmax())]

    def suggest(self, text):
        pieces = inbox.parts(text)
        if len(pieces)>40 or any(len(t)>500 for t in pieces):
            return [inbox.card(text, "hold")]
        return inbox.group(pieces, [self.label(t) for t in pieces])


def check(model, dataset="intent-check.json"):
    import statistics
    import time
    checks = json.loads((HERE/dataset).read_text())
    for name, classify in [("rules", inbox.label), ("e5", model.label)]:
        times, hits, unexpected = [], 0, 0
        active = {"change", "task", "preference"}
        for expected, text in checks:
            start = time.perf_counter()
            actual = classify(text)
            times.append((time.perf_counter()-start)*1000)
            hits += actual == expected
            unexpected += actual in active and expected not in active
            if actual != expected:
                print(json.dumps(dict(model=name, expected=expected, suggested=actual, prompt=text)))
        print(json.dumps(dict(dataset=dataset, model=name, correct=hits, total=len(checks), unexpected=unexpected,
                              median_ms=round(statistics.median(times),2))))
    if dataset=="intent-check.json":
        return check(model, "intent-unseen.json")
    cases = inbox.cases()
    results = [inbox.score(model.suggest(t), e.split()) for _,t,e in cases]
    print(json.dumps(dict(replay=sum(p for p,u in results), total=len(cases),
                          unexpected=sum(u for p,u in results), seed_examples=len(model.base))))
