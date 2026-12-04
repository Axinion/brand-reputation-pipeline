import pytest

from nlp.sentiment_engine import DemoClassifier, infer_mentions, map_distilbert_label


def row():
    return dict(id="1", normalized_text="good service", rating=5)


def test_no_rating_leakage_and_aspects():
    a = row()
    b = a | {"rating": 1}

    def extractor(texts):
        return [
            {
                "aspect": ["price", "cost"],
                "sentiment": ["NEGATIVE", "NEGATIVE"],
                "confidence": [0.8, 0.9],
            }
            for t in texts
        ]

    p, aspects = infer_mentions([a], DemoClassifier(), extractor=extractor)
    q, _ = infer_mentions([b], DemoClassifier())
    assert p[0].label == q[0].label == "POSITIVE"
    assert p[0].probabilities == q[0].probabilities
    assert len(aspects) == 2
    assert map_distilbert_label("POSITIVE", 0.6) == "ABSTAIN"
    assert infer_mentions([a], DemoClassifier(), threshold=0.9)[0][0].label == "ABSTAIN"
    assert (
        infer_mentions([a | {"normalized_text": "ordinary service"}], DemoClassifier())[0][0].label
        == "NEUTRAL"
    )


def test_mismatch():
    class Broken(DemoClassifier):
        def predict(self, items):
            return []

    p, _ = infer_mentions([row()], Broken())
    assert len(p) == 1 and p[0].label == "ERROR"
    with pytest.raises(ValueError):
        infer_mentions([row()], DemoClassifier(), extractor=lambda texts: [])
    with pytest.raises(ValueError):
        infer_mentions(
            [row()],
            DemoClassifier(),
            extractor=lambda texts: [{"aspect": ["price"], "sentiment": [], "confidence": []}],
        )


def test_invalid_probs():
    class Broken(DemoClassifier):
        def predict(self, items):
            return [
                {
                    "id": "1",
                    "probabilities": {"NEGATIVE": float("nan"), "NEUTRAL": 0.5, "POSITIVE": 0.5},
                    "truncated": False,
                }
            ]

    assert infer_mentions([row()], Broken())[0][0].label == "ERROR"
