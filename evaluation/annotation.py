"""Private, prediction-blind annotation export from owner-approved records."""

import csv
import json
import random
from collections import defaultdict
from pathlib import Path


def export_annotations(records, output, per_source=100, seed=42):
    groups = defaultdict(list)
    for r in records:
        if not r.get("synthetic"):
            groups[r["source"]].append(r)
    rng = random.Random(seed)
    selected = []
    for source in sorted(groups):
        candidates = sorted(groups[source], key=lambda r: r["id"])
        selected.extend(rng.sample(candidates, min(per_source, len(candidates))))
    with Path(output).open("w", newline="") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=[
                "id",
                "source",
                "text",
                "language",
                "overall_label",
                "ambiguous",
                "aspect_terms_json",
                "annotator",
                "notes",
            ],
        )
        writer.writeheader()
        for r in selected:
            writer.writerow(
                {
                    "id": r["id"],
                    "source": r["source"],
                    "text": r["text"],
                    "language": r.get("language", "unknown"),
                }
            )
    return len(selected)


def aspect_metrics(gold, predicted):
    """Exact casefolded term/category/joint sets, per native item. No fuzzy matches."""
    result = {}
    for name, fields in {
        "term": ("mention_id", "term"),
        "category": ("mention_id", "category"),
        "joint": ("mention_id", "term", "category", "label"),
    }.items():

        def keys(rows):
            return {tuple(str(r[k]).strip().casefold() for k in fields) for r in rows}

        a, b = keys(gold), keys(predicted)
        tp = len(a & b)
        result[name] = {
            "precision": tp / len(b) if b else None,
            "recall": tp / len(a) if a else None,
            "f1": 2 * tp / (len(a) + len(b)) if a or b else None,
            "gold": len(a),
            "predicted": len(b),
        }
    return result


if __name__ == "__main__":
    import argparse

    p = argparse.ArgumentParser()
    p.add_argument("--input", required=True, type=Path)
    p.add_argument("--output", required=True, type=Path)
    p.add_argument("--per-source", type=int, default=100)
    p.add_argument("--permissions", required=True)
    a = p.parse_args()
    if a.per_source < 1:
        raise SystemExit("per-source must be positive")
    from pipeline.permissions import permission

    permission(a.permissions, "approved_export", {"annotate"}, a.input)
    data = json.loads(a.input.read_text())
    print(export_annotations(data["records"], a.output, a.per_source))
