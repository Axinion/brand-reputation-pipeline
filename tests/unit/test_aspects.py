import pytest

from nlp.aspects import AspectSpan, decode_spans
from nlp.sentiment_engine import validate_aspects
from pipeline.contracts import stable_id


def probabilities(label):
    return {label: 0.9, "O": 0.1} if label != "O" else {"O": 1.0}


def test_joint_bio_offsets_and_unknown():
    text = "price and price are different"
    offsets = [(0, 5), (6, 9), (10, 15), (16, 19), (20, 29)]
    labels = ["B-ASP-Negative", "O", "B-ASP-Positive", "O", "B-ASP-Unknown"]
    spans = decode_spans(text, offsets, labels, [probabilities(label) for label in labels])
    assert [(r["term"], r["label"], r["start"]) for r in spans] == [
        ("price", "NEGATIVE", 0),
        ("price", "POSITIVE", 10),
        ("different", "UNKNOWN", 20),
    ]
    assert spans[-1]["reason"] == "model_unknown_polarity"
    assert spans[0]["category"] == "price"
    result = {
        "format": "spans-v1",
        "spans": spans,
        "truncated": False,
        "output_id": stable_id(text),
    }
    validated = validate_aspects({"id": "1", "normalized_text": text}, result, "test-version")
    assert len(validated[0]["spans"]) == 3
    with pytest.raises(ValueError):
        validate_aspects({"id": "1", "normalized_text": "wrong"}, result, "test-version")


def test_subwords_truncation_and_bad_outputs():
    text = "customer support"
    labels = ["B-ASP-Negative", "I-ASP-Negative"]
    p = [probabilities(label) for label in labels]
    spans = decode_spans(text, [(0, 8), (9, 16)], labels, p, truncated=True)
    assert spans[0]["term"] == text and spans[0]["label"] == "ABSTAIN"
    assert decode_spans("okay", [(0, 4)], ["O"], [{"O": 1}]) == []
    with pytest.raises(ValueError):
        decode_spans(text, [(0, 8)], labels, p)
    with pytest.raises(ValueError):
        decode_spans(text, [(0, 99)], labels[:1], p[:1])
    with pytest.raises(ValueError):
        decode_spans(text, [(0, 8)], ["invalid"], p[:1])
    with pytest.raises(ValueError):
        AspectSpan(start=4, end=2, term="x", label="NEUTRAL", category="other", confidence=0.8)


def test_offsets_trim_tokenizer_boundary_spaces_without_changing_text():
    spans = decode_spans(
        " price is high", [(0, 6)], ["B-ASP-Negative"], [probabilities("B-ASP-Negative")]
    )
    assert spans[0]["term"] == "price" and spans[0]["start"] == 1 and spans[0]["end"] == 6
    with pytest.raises(ValueError):
        decode_spans("word", [(0, 4)], ["O"], [{"O": 1.5}])
