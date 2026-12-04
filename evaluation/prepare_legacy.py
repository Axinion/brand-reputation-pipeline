"""Create a PRIVATE frozen exploratory dataset; never reuse historical predictions."""

import csv
import hashlib
import json
from contextlib import closing
from pathlib import Path

import database
from pipeline.contracts import stable_id
from scrapers.normalizer import clean_text


def prepare(csv_path, db_path, output):
    with Path(csv_path).open() as f:
        source = list(csv.DictReader(f))
    records = []
    excluded = {"synthetic": 0, "missing_metadata": 0, "invalid_label": 0}
    with closing(database.connect(db_path, readonly=True)) as db:
        for r in source:
            native = r["mention_id"]
            meta = db.execute(
                "SELECT timestamp,source,id FROM raw_mentions WHERE id=?", (native,)
            ).fetchone()
            if native.startswith("mock_"):
                excluded["synthetic"] += 1
                continue
            if not meta:
                excluded["missing_metadata"] += 1
                continue
            label = r["true_label"].upper().strip()
            if label not in {"NEGATIVE", "NEUTRAL", "POSITIVE"}:
                excluded["invalid_label"] += 1
                continue
            text = clean_text(r["text"])
            records.append(
                {
                    "id": native,
                    "native_id": native,
                    "text": text,
                    "true_label": label,
                    "source": meta["source"],
                    "timestamp": meta["timestamp"],
                    "cluster_id": stable_id(text.casefold()),
                    "language": "en",
                    "synthetic": False,
                    "slices": (["neutral"] if label == "NEUTRAL" else [])
                    + (["short"] if len(text) < 60 else [])
                    + (["long"] if len(text) > 1000 else [])
                    + (
                        ["negation"]
                        if any(
                            w in text.lower().split() for w in ("not", "never", "don't", "isn't")
                        )
                        else []
                    ),
                }
            )
    clusters = {}
    for r in records:
        clusters.setdefault(r["cluster_id"], []).append(r)
    ordered = sorted(clusters, key=lambda c: max(r["timestamp"] for r in clusters[c]))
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
    out = {
        "synthetic": False,
        "provenance": "Legacy manual CSV; annotator identity, blinding, agreement, sampling and rights UNVERIFIED. Local exploratory evaluation only; not independent gold. Predictions regenerated from text. Synthetic IDs excluded. Chronological duplicate-cluster split; group interval overlap possible, not a strict temporal generalization study.",
        "source_sha256": hashlib.sha256(Path(csv_path).read_bytes()).hexdigest(),
        "excluded": excluded,
        "records": records,
    }
    Path(output).parent.mkdir(parents=True, exist_ok=True)
    Path(output).write_text(json.dumps(out, indent=2) + "\n")
    return {
        "included": len(records),
        "clusters": len(clusters),
        "excluded": excluded,
        "split_sizes": {s: sum(r["split"] == s for r in records) for s in ("train", "dev", "test")},
    }


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--csv", default="nlp/manual_labels.csv")
    parser.add_argument("--db", default="data/brand_mentions.db")
    parser.add_argument("--output", default="runtime/evaluation/legacy-frozen.json")
    a = parser.parse_args()
    print(json.dumps(prepare(a.csv, a.db, a.output), indent=2))
