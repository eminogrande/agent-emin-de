import json
import unittest

from scripts.decisions import Decisions, SEED, normalized


class TestDecisions(unittest.TestCase):
    def test_training_and_evaluation_are_separate(self):
        seed = json.loads(SEED.read_text())
        extra = json.loads(SEED.with_name("status-seed.json").read_text())
        self.assertEqual(set(seed) & set(extra), {"chat"})
        for lang in ("en", "de"):
            seed["chat"][lang].extend(extra["chat"][lang])
        seed.update({k:v for k,v in extra.items() if k != "chat"})
        self.assertEqual(set(seed), {"tools", "install", "memory", "vision", "web", "chat", "name", "setup", "wallet", "audio", "retry", "purpose"})
        samples = set()
        for group in seed.values():
            self.assertEqual(set(group), {"en", "de"})
            for phrases in group.values():
                self.assertTrue(phrases)
                for phrase in phrases:
                    key = phrase.strip().casefold()
                    self.assertTrue(key)
                    self.assertNotIn(key, samples)
                    samples.add(key)
        checks = json.loads(SEED.with_name("decision-check.json").read_text())
        self.assertEqual({(k, lang) for k, lang, _ in checks},
                         {(k, lang) for k in seed for lang in ("en", "de")})
        pairs = json.loads(SEED.with_name("capability-pairs.json").read_text())
        probes = [t for _, _, t in checks] + [case["voice"] for group in pairs.values() for case in group]
        holdout = json.loads(SEED.with_name("decision-holdout.json").read_text())
        fresh_probes = json.loads(SEED.with_name("decision-fresh.json").read_text())
        self.assertEqual({(k,lang) for k, lang, _ in fresh_probes}, {(k,lang) for k in seed for lang in ("en", "de")})
        challenge = json.loads(SEED.with_name("decision-challenge.json").read_text())
        self.assertEqual({(k,lang) for k,lang,_ in challenge},{(k,lang) for k in seed for lang in ("en","de")})
        holdout += fresh_probes + challenge
        fresh = {normalized(t).casefold() for _,_,t in holdout}
        self.assertEqual(len(fresh),len(holdout))
        self.assertFalse(fresh.intersection(normalized(t).casefold() for t in probes))
        self.assertFalse({normalized(t).casefold() for t in samples}.intersection(
            fresh | {normalized(t).casefold() for t in probes}))

    def test_empty_and_oversize_inputs_abstain_before_inference(self):
        classifier = Decisions.__new__(Decisions)
        for text in ("", "  ", None, "a" * 501):
            self.assertEqual(classifier.predict(text), "chat")

    def test_predict_uses_scores_even_for_training_examples(self):
        try:
            import numpy as np
        except ImportError:
            self.skipTest("NumPy is only installed with the optional E5 component")
        classifier = Decisions.__new__(Decisions)
        classifier.labels = ("chat", "vision")
        classifier.embed = lambda text: np.array([1.0])
        text = json.loads(SEED.read_text())["vision"]["en"][0]
        for scores, expected in [
            ([.45, .55, .1], ("chat", "en")),
            ([.1, .4, .9], ("chat", "de")),
            ([.1, .9, .9], ("vision", "de")),
        ]:
            classifier.coef = np.array([scores])
            classifier.status = classifier.labels, classifier.coef
            self.assertEqual(classifier.predict_with_language(text), expected)

    def test_specific_service_question_uses_one_vector_and_can_abstain(self):
        try:
            import numpy as np
        except ImportError:
            self.skipTest("Optional E5 dependencies missing")
        from unittest.mock import Mock
        model = Decisions.__new__(Decisions)
        model.embed = Mock(return_value=np.array([1.0]))
        model.labels = ("chat","tools")
        model.coef = np.array([[.1,.9,.1]])
        model.status = ("chat","purpose"),np.array([[.2,.7,.1]])
        self.assertEqual(model.predict("explain this service"),"purpose")
        model.embed.assert_called_once()
        model.status = ("chat","purpose"),np.array([[.4,.5,.1]])
        self.assertEqual(model.predict("which services"),"tools")
        self.assertEqual(model.embed.call_count,2)
