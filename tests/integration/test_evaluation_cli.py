import json
from pathlib import Path

import pytest

from nlp.evaluator import evaluate
from pipeline.cli import main


def test_frozen_evaluation_and_cli(tmp_path, capsys):
    pytest.importorskip("sklearn")
    data = Path(__file__).resolve().parents[2] / "evaluation/fixture.json"
    out = evaluate(data, tmp_path / "one")
    again = evaluate(data, tmp_path / "two")
    assert out["metrics"] == again["metrics"]
    assert out["metrics"]["train_majority"]["accuracy"] == pytest.approx(1 / 3)
    assert out["metrics"]["tfidf_logistic"]["macro_f1"] == 1
    assert out["manifest"]["split_ids"]["test"] == [f"test-{i}" for i in range(6)]
    main(["demo", "--db", str(tmp_path / "cli.db"), "--output", str(tmp_path / "reports")])
    captured = capsys.readouterr().out
    assert json.loads(captured)["current"]["eligible"] == 12


def test_invalid_dataset(tmp_path):
    pytest.importorskip("sklearn")
    p = tmp_path / "wrong.json"
    p.write_text(json.dumps({"synthetic": False, "records": []}))
    with pytest.raises(ValueError):
        evaluate(p, tmp_path / "output")
