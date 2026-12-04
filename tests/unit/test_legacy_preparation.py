"""All content/labels in this test are authored software fixtures, not human observations."""

import csv
import json
import sqlite3

from evaluation.prepare_legacy import prepare
from nlp.evaluator import validate_splits


def test_legacy_preparation_discards_historic_predictions_and_mock_ids(tmp_path):
    dbpath = tmp_path / "legacy.db"
    rows = []
    with sqlite3.connect(dbpath) as db:
        db.execute("CREATE TABLE raw_mentions(id,timestamp,source)")
        for i in range(20):
            identity = f"test-native-{i}"
            db.execute(
                "INSERT INTO raw_mentions VALUES(?,?,?)",
                (identity, f"2026-11-{i + 1:02d}T00:00:00Z", "news"),
            )
            rows.append(
                dict(
                    mention_id=identity,
                    text=f"Authored software text number {i}",
                    true_label=["NEGATIVE", "NEUTRAL", "POSITIVE"][i % 3],
                    predicted="DO NOT REUSE",
                )
            )
        rows.extend(
            [
                dict(
                    mention_id="mock_demo",
                    text="Synthetic ID must be excluded",
                    true_label="POSITIVE",
                    predicted="DO NOT REUSE",
                ),
                dict(
                    mention_id="not-found",
                    text="No metadata",
                    true_label="POSITIVE",
                    predicted="DO NOT REUSE",
                ),
                dict(
                    mention_id="bad",
                    text="Invalid label",
                    true_label="INVALID",
                    predicted="DO NOT REUSE",
                ),
            ]
        )
        db.execute("INSERT INTO raw_mentions VALUES('bad','2026-11-01T00:00:00Z','news')")
    source = tmp_path / "legacy.csv"
    with source.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    target = tmp_path / "frozen.json"
    stats = prepare(source, dbpath, target)
    assert stats["included"] == 20 and stats["excluded"] == {
        "synthetic": 1,
        "missing_metadata": 1,
        "invalid_label": 1,
    }
    frozen = json.loads(target.read_text())
    validate_splits(frozen["records"])
    assert all("predicted" not in r for r in frozen["records"])
