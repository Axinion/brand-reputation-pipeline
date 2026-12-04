import json
import sqlite3

import pytest

from evaluation.prepare_weak import prepare
from nlp.evaluator import validate_splits


def test_weak_labels_restricted_to_reviews(tmp_path):
    dbpath = tmp_path / "legacy.db"
    with sqlite3.connect(dbpath) as db:
        db.execute("CREATE TABLE raw_mentions(id,source,source_detail,text,timestamp,score)")
        for i in range(18):
            db.execute(
                "INSERT INTO raw_mentions VALUES(?,?,?,?,?,?)",
                (
                    str(i),
                    "app_review",
                    "google_play",
                    f"Authored review number {i}",
                    "2026-12-01T00:00:00Z",
                    1 + i % 5,
                ),
            )
        db.execute(
            "INSERT INTO raw_mentions VALUES('votes','reddit','example','A vote is not a rating','2026-12-01T00:00:00Z',5)"
        )
        db.execute(
            "INSERT INTO raw_mentions VALUES('bad','app_review','google_play','Invalid rating','2026-12-01T00:00:00Z',0)"
        )
    out = tmp_path / "frozen.json"
    stats = prepare(dbpath, out, limit=18)
    assert stats["eligible"] == 18 and stats["excluded_invalid_or_synthetic"] == 1
    data = json.loads(out.read_text())
    validate_splits(data["records"])
    assert data["label_source"].startswith("review-star")
    assert all(r["source"] == "google_play" for r in data["records"])
    with pytest.raises(ValueError):
        prepare(dbpath, out, limit=2)
