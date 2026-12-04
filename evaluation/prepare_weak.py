"""Freeze text-only inference inputs and separate review-star weak labels from private legacy data."""

import hashlib
import json
from contextlib import closing
from pathlib import Path

import database
from nlp.evaluator import _map_stars_to_label
from pipeline.contracts import stable_id, utc
from scrapers.normalizer import clean_text


def prepare(db_path, output, limit=300):
    if limit < 10:
        raise ValueError("at least ten selected records required")
    records = []
    excluded = 0
    with closing(database.connect(db_path, readonly=True)) as db:
        rows = db.execute(
            "SELECT id,source,source_detail,text,timestamp,score FROM raw_mentions WHERE source='app_review' AND source_detail IN ('google_play','app_store') ORDER BY timestamp,id"
        ).fetchall()
        for row in rows:
            r = dict(row)
            label = _map_stars_to_label(r["score"], r["source"], r["source_detail"])
            text = clean_text(r["text"])
            try:
                timestamp = utc(r["timestamp"])
            except ValueError:
                excluded += 1
                continue
            if label is None or not text or r["id"].startswith("mock_"):
                excluded += 1
                continue
            records.append(
                {
                    "id": r["id"],
                    "native_id": r["id"],
                    "source": r["source_detail"],
                    "text": text,
                    "timestamp": timestamp,
                    "true_label": label,
                    "cluster_id": stable_id(text.casefold()),
                    "language": "en",
                    "synthetic": False,
                    "slices": (["neutral"] if label == "NEUTRAL" else [])
                    + (["short"] if len(text) < 60 else [])
                    + (["long"] if len(text) > 1000 else []),
                }
            )
    eligible = len(records)
    records = records[-limit:]
    clusters = {}
    for r in records:
        clusters.setdefault(r["cluster_id"], []).append(r)
    ordered = sorted(clusters, key=lambda c: (max(r["timestamp"] for r in clusters[c]), c))
    for i, c in enumerate(ordered):
        split = (
            "train"
            if i < int(0.6 * len(ordered))
            else "dev"
            if i < int(0.8 * len(ordered))
            else "test"
        )
        for r in clusters[c]:
            r["split"] = split
    manifest = {
        "synthetic": False,
        "label_source": "review-star weak labels, not human text gold",
        "provenance": "Private legacy Google Play/App Store records; source rights and declared English unverified. Frozen newest-N selection independent of scoring. Ratings never passed into inference. Duplicate-group chronological split; no population quality claim.",
        "population": {
            "review_rows": len(rows),
            "eligible": eligible,
            "excluded_invalid_or_synthetic": excluded,
            "selected": len(records),
            "selection": "newest publication timestamp and native ID; fixed limit before splitting",
            "limit": limit,
        },
        "source_sha256": hashlib.sha256(Path(db_path).read_bytes()).hexdigest(),
        "records": records,
    }
    Path(output).parent.mkdir(parents=True, exist_ok=True)
    Path(output).write_text(json.dumps(manifest, indent=2) + "\n")
    return manifest["population"] | {
        "split_sizes": {s: sum(r["split"] == s for r in records) for s in ("train", "dev", "test")}
    }


if __name__ == "__main__":
    import argparse

    p = argparse.ArgumentParser()
    p.add_argument("--db", default="data/brand_mentions.db")
    p.add_argument("--output", default="runtime/evaluation/weak-frozen.json")
    p.add_argument("--limit", type=int, default=300)
    a = p.parse_args()
    print(json.dumps(prepare(a.db, a.output, a.limit), indent=2))
