import pytest

from nlp.evaluator import (
    _map_stars_to_label,
    calibration,
    compute_metrics,
    paired_bootstrap,
    validate_splits,
)


def test_metrics():
    rows = [
        {"id": str(i), "cluster_id": str(i), "true_label": t, "predicted_label": p}
        for i, (t, p) in enumerate(
            [
                ("POSITIVE", "POSITIVE"),
                ("NEGATIVE", "POSITIVE"),
                ("NEUTRAL", "ABSTAIN"),
                ("NEGATIVE", None),
            ]
        )
    ]
    m = compute_metrics(rows)
    assert m["accuracy"] == 0.25 and m["coverage"] == 0.5 and m["accepted_accuracy"] == 0.5
    assert m["per_class"]["NEGATIVE"]["recall"] == 0
    assert m["confusion_matrix"][0][-1] == 1
    assert compute_metrics([])["accuracy"] is None
    assert compute_metrics([rows[0]])["per_class"]["NEUTRAL"]["f1"] is None
    assert paired_bootstrap(rows, rows)["accuracy_delta_ci95"] == [0, 0]


def test_stars_and_calibration():
    assert _map_stars_to_label(99) is None
    assert _map_stars_to_label(5, "reddit") is None
    assert _map_stars_to_label(3) == "NEUTRAL"
    r = {
        "true_label": "POSITIVE",
        "probabilities": {"POSITIVE": 0.8, "NEGATIVE": 0.1, "NEUTRAL": 0.1},
    }
    c = calibration([r])
    assert c["ece"] == pytest.approx(0.2) and c["brier"] == pytest.approx(0.06)
    assert calibration([])["brier"] is None
    with pytest.raises(ValueError):
        calibration([r | {"probabilities": {"POSITIVE": 2}}])


def test_leakage():
    rows = [
        dict(split=s, cluster_id=str(i), native_id=str(i), true_label="POSITIVE", text=f"text{i}")
        for i, s in enumerate(["train", "dev", "test"])
    ]
    validate_splits(rows)
    rows[2]["cluster_id"] = "0"
    with pytest.raises(ValueError):
        validate_splits(rows)


def test_annotation_blindness_and_aspects(tmp_path):
    import csv

    from evaluation.annotation import aspect_metrics, export_annotations

    path = tmp_path / "annotations.csv"
    assert (
        export_annotations(
            [
                {
                    "id": "1",
                    "text": "original fixture",
                    "source": "news",
                    "predicted": "POSITIVE",
                    "synthetic": False,
                }
            ],
            path,
        )
        == 1
    )
    rows = list(csv.DictReader(path.open()))
    assert "predicted" not in rows[0] and rows[0]["overall_label"] == ""
    gold = [{"mention_id": "1", "term": "Price", "category": "price", "label": "NEGATIVE"}]
    pred = [gold[0] | {"label": "POSITIVE"}]
    metrics = aspect_metrics(gold, pred)
    assert metrics["term"]["f1"] == 1 and metrics["joint"]["f1"] == 0
    assert aspect_metrics([], [])["joint"]["f1"] is None
