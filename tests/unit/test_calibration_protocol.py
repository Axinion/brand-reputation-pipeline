import pytest

from evaluation.calibration import fit_development, temperature_scale


def records():
    rows = []
    for i, label in enumerate(("NEGATIVE", "NEUTRAL", "POSITIVE")):
        rows.append(
            dict(
                id=str(i),
                split="dev",
                true_label=label,
                probabilities={
                    candidate: (0.6 if candidate == label else 0.2)
                    for candidate in ("NEGATIVE", "NEUTRAL", "POSITIVE")
                },
            )
        )
    return rows


def test_development_only_calibration_and_coverage():
    result = fit_development(records(), min_coverage=1, min_class_support=1)
    assert result["nll_after"] <= result["nll_before"]
    assert result["selected_development_metrics"]["coverage"] == 1
    assert result["selected_development_metrics"]["macro_f1"] == 1
    assert sum(temperature_scale(records()[0]["probabilities"], 2).values()) == pytest.approx(1)
    with pytest.raises(ValueError, match="development"):
        fit_development([r | {"split": "test"} for r in records()], 1, 1)
    with pytest.raises(ValueError, match="support"):
        fit_development(records(), 1, 2)
    with pytest.raises(ValueError):
        temperature_scale({"NEGATIVE": float("nan"), "NEUTRAL": 0, "POSITIVE": 1}, 1)
    with pytest.raises(ValueError):
        temperature_scale(records()[0]["probabilities"], 0)


def test_development_scoring_never_predicts_test_examples(tmp_path, monkeypatch):
    import json
    from pathlib import Path

    from evaluation.calibration import score_development
    from nlp.sentiment_engine import DemoClassifier

    seen = []

    class Spy(DemoClassifier):
        def predict(self, items):
            seen.extend(row["id"] for row in items)
            return super().predict(items)

    monkeypatch.setattr("nlp.sentiment_engine.get_classifier", lambda *_: Spy())
    dataset = Path(__file__).resolve().parents[2] / "evaluation/fixture.json"
    result = score_development(dataset, tmp_path / "dev.json", synthetic_demo=True)
    assert result["test_rows_scored"] == 0 and set(seen) == {"dev-0", "dev-1", "dev-2"}
    data = json.loads((tmp_path / "dev.json").read_text())
    assert all(row["split"] == "dev" for row in data["records"])


def test_calibration_cli_keeps_synthetic_fits_non_deployable(tmp_path, monkeypatch, capsys):
    import json
    import sys
    from pathlib import Path

    from evaluation.calibration import main
    from nlp.sentiment_engine import DemoClassifier

    monkeypatch.setattr("nlp.sentiment_engine.get_classifier", lambda *_: DemoClassifier())
    dataset = Path(__file__).resolve().parents[2] / "evaluation/fixture.json"
    predictions = tmp_path / "dev.json"
    fit = tmp_path / "fit.json"
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "calibration",
            "score-dev",
            "--dataset",
            str(dataset),
            "--output",
            str(predictions),
            "--synthetic-demo",
        ],
    )
    main()
    assert json.loads(capsys.readouterr().out)["test_rows_scored"] == 0
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "calibration",
            "fit",
            "--predictions",
            str(predictions),
            "--output",
            str(fit),
            "--min-coverage",
            "1",
            "--min-class-support",
            "1",
        ],
    )
    main()
    output = json.loads(fit.read_text())
    assert (
        output["synthetic"] is True
        and output["status"] == "development_fit_only_not_approved_for_deployment"
    )
