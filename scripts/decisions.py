"""Describe public capabilities from a shared encoder. A prediction grants no access."""
import json
from pathlib import Path

from emin.links import LINK

SEED = Path(__file__).with_name("decision-seed.json")


def normalized(text):
    # Domain names vary between providers. Only normalize the classifier input.
    return LINK.sub("this link", text)


class Decisions:
    def __init__(self, embed):
        import numpy as np

        self.embed = embed
        seed = json.loads(SEED.read_text())
        extra = json.loads(SEED.with_name("status-seed.json").read_text())

        def examples(groups):
            return [(embed(normalized(t)), i, lang == "de") for i, group in enumerate(groups.values())
                    for lang, texts in group.items() for t in texts]

        def fit(labels, samples):
            x = np.stack([v for v, _, _ in samples])
            y = np.eye(len(labels))[[i for _, i, _ in samples]]
            y = np.column_stack((y, [de for _, _, de in samples]))
            return x.T @ np.linalg.solve(x @ x.T + .1 * np.eye(len(x)), y)

        # Leave existing decision boundaries intact. For the second pass the
        # original examples all count as negatives. Each text is encoded once.
        base = examples(seed)
        self.labels = tuple(seed)
        self.coef = fit(self.labels, base)
        labels = tuple(extra)
        negatives = [(v, labels.index("chat"), de) for v, _, de in base]
        self.status = labels, fit(labels, examples(extra) + negatives)

    @staticmethod
    def classify(vector, labels, coef):
        values = vector @ coef
        language = "de" if values[-1] > .5 else "en"
        scores = values[:-1]
        best = scores.argmax()
        if scores[best] < .45 or scores[best] - sorted(scores)[-2] < .15:
            return "chat", language, 0.0
        return labels[best], language, scores[best]

    def predict_with_language(self, text):
        if not isinstance(text, str) or not text.strip() or len(text) > 500:
            return "chat", "en"
        vector = self.embed(normalized(text))
        result = self.classify(vector, self.labels, self.coef)
        second = self.classify(vector, *self.status)
        if second[0] != "chat" and (result[0] == "chat" or second[2] > result[2]):
            return second[:2]
        return result[:2]

    def predict(self, text):
        return self.predict_with_language(text)[0]


if __name__ == "__main__":
    import argparse

    from .intent import Intent

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--weights", type=Path, default=Path.home() / ".cache" / "emin-e5")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--holdout", action="store_true")
    group.add_argument("--fresh", action="store_true")
    group.add_argument("--challenge", action="store_true")
    args = parser.parse_args()
    model = Decisions(Intent(args.weights).embed)
    split = next((key for key in ("challenge","fresh","holdout") if getattr(args,key)), "check")
    checks = json.loads(SEED.with_name(f"decision-{split}.json").read_text())
    missed = 0
    for topic, language, text in checks:
        actual = model.predict_with_language(text)
        if actual != (topic, language):
            missed += 1
            print(json.dumps(dict(expected=[topic, language], predicted=actual, prompt=text), ensure_ascii=False))
    print(json.dumps(dict(total=len(checks), passed=len(checks) - missed, review=missed)))
    raise SystemExit(int(bool(missed)))
