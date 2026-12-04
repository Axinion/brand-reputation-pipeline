"""Development-only probability calibration/abstention fitting; never tune on test rows."""

import hashlib
import json
import math
from pathlib import Path

from nlp.evaluator import calibration, compute_metrics, validate_splits
from pipeline.contracts import LABELS


def temperature_scale(probabilities, temperature):
    if not math.isfinite(temperature) or temperature <= 0:
        raise ValueError("positive temperature required")
    if (
        set(probabilities) != set(LABELS)
        or any(not math.isfinite(p) or not 0 <= p <= 1 for p in probabilities.values())
        or abs(sum(probabilities.values()) - 1) > 1e-5
    ):
        raise ValueError("invalid three-class probabilities")
    logits = {label: math.log(max(p, 1e-12)) / temperature for label, p in probabilities.items()}
    offset = max(logits.values())
    values = {label: math.exp(value - offset) for label, value in logits.items()}
    total = sum(values.values())
    return {label: value / total for label, value in values.items()}


def fit_development(
    rows, min_coverage, min_class_support, temperatures=(0.5, 0.75, 1.0, 1.5, 2.0, 3.0)
):
    if not rows or not 0 < min_coverage <= 1 or min_class_support < 1:
        raise ValueError("invalid development fitting protocol")
    if any(r.get("split") != "dev" for r in rows):
        raise ValueError("only frozen development rows may fit calibration")
    if len({r["id"] for r in rows}) != len(rows):
        raise ValueError("duplicate development IDs")
    if any(sum(r["true_label"] == label for r in rows) < min_class_support for label in LABELS):
        raise ValueError("development class support below declared protocol minimum")
    for row in rows:
        temperature_scale(row["probabilities"], 1)

    def nll(temperature):
        return -sum(
            math.log(
                max(temperature_scale(r["probabilities"], temperature)[r["true_label"]], 1e-12)
            )
            for r in rows
        ) / len(rows)

    temperature = min(temperatures, key=lambda t: (nll(t), abs(math.log(t))))
    scaled = [
        r | {"probabilities": temperature_scale(r["probabilities"], temperature)} for r in rows
    ]
    thresholds = sorted({0.0, *[max(r["probabilities"].values()) for r in scaled]})
    candidates = []
    for threshold in thresholds:
        scored = [
            r
            | {
                "predicted_label": max(r["probabilities"], key=r["probabilities"].get)
                if max(r["probabilities"].values()) >= threshold
                else "ABSTAIN"
            }
            for r in scaled
        ]
        metrics = compute_metrics(scored)
        if metrics["coverage"] >= min_coverage:
            candidates.append(
                (metrics["macro_f1"], metrics["coverage"], -threshold, threshold, metrics)
            )
    chosen = max(candidates, key=lambda c: c[:3])
    before = [
        r | {"predicted_label": max(r["probabilities"], key=r["probabilities"].get)} for r in rows
    ]
    after = [
        r | {"predicted_label": max(r["probabilities"], key=r["probabilities"].get)} for r in scaled
    ]
    return {
        "temperature": temperature,
        "abstention_threshold": chosen[3],
        "development_ids": [r["id"] for r in rows],
        "n": len(rows),
        "protocol": {
            "minimum_coverage": min_coverage,
            "minimum_class_support": min_class_support,
            "temperature_grid": list(temperatures),
            "temperature_objective": "development negative log likelihood",
            "threshold_objective": "full-population macro F1 subject to predeclared coverage; ties favor coverage then lower threshold",
        },
        "nll_before": nll(1),
        "nll_after": nll(temperature),
        "calibration_before": calibration(before),
        "calibration_after": calibration(after),
        "selected_development_metrics": chosen[4],
        "independent_test_status": "not evaluated by this fitting function",
    }


def score_development(dataset, output, permissions_path=None, synthetic_demo=False):
    from nlp.sentiment_engine import get_classifier, infer_mentions

    raw = Path(dataset).read_bytes()
    data = json.loads(raw)
    if synthetic_demo:
        if data.get("synthetic") is not True or any(
            r.get("synthetic") is not True for r in data["records"]
        ):
            raise ValueError("synthetic scoring requires explicit synthetic provenance")
        rights = {"mode": "synthetic_demo"}
    else:
        from pipeline.permissions import permission

        if permissions_path is None:
            raise PermissionError(
                "owner-approved inference permission required for real development data"
            )
        rights = permission(permissions_path, "approved_export", {"infer"}, dataset)
    validate_splits(data["records"])
    rows = [r for r in data["records"] if r["split"] == "dev"]
    registry = json.loads(
        (Path(__file__).resolve().parents[1] / "nlp/model_registry.json").read_text()
    )
    model_id = next(key for key in registry if "twitter-roberta" in key)
    classifier = get_classifier(model_id, registry[model_id]["revision"])
    predictions, _ = infer_mentions(
        [{"id": r["id"], "normalized_text": r["text"]} for r in rows], classifier
    )
    if any(p.label == "ERROR" for p in predictions):
        raise RuntimeError("development prediction failure")
    result = {
        "synthetic": data.get("synthetic", False),
        "label_source": data.get("label_source"),
        "annotation_provenance": data.get("provenance"),
        "frozen_dataset_sha256": hashlib.sha256(raw).hexdigest(),
        "model_checkpoint": classifier.version,
        "head": "three_class",
        "source_permissions": rights,
        "records": [
            r | {"probabilities": p.probabilities} for r, p in zip(rows, predictions, strict=True)
        ],
        "test_rows_scored": 0,
    }
    with Path(output).open("x") as f:
        json.dump(result, f, indent=2)
        f.write("\n")
    return {
        "development_examples": len(rows),
        "test_rows_scored": 0,
        "model_checkpoint": classifier.version,
    }


def main():
    import argparse

    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="command", required=True)
    c = sub.add_parser("score-dev")
    c.add_argument("--dataset", required=True)
    c.add_argument("--output", required=True)
    c.add_argument("--permissions")
    c.add_argument("--synthetic-demo", action="store_true")
    c = sub.add_parser("fit")
    c.add_argument("--predictions", required=True)
    c.add_argument("--output", required=True)
    c.add_argument("--min-coverage", type=float, required=True)
    c.add_argument("--min-class-support", type=int, required=True)
    a = p.parse_args()
    if a.command == "score-dev":
        result = score_development(a.dataset, a.output, a.permissions, a.synthetic_demo)
    else:
        raw = Path(a.predictions).read_bytes()
        data = json.loads(raw)
        if data.get("head") != "three_class":
            raise ValueError("only genuine three-class outputs may fit this calibrator")
        result = fit_development(data["records"], a.min_coverage, a.min_class_support) | {
            "model_checkpoint": data["model_checkpoint"],
            "predictions_sha256": hashlib.sha256(raw).hexdigest(),
            "synthetic": data.get("synthetic", False),
            "label_source": data.get("label_source"),
            "status": "development_fit_only_not_approved_for_deployment",
            "note": "Needs representative independent human labels, provenance review and a subsequent untouched test evaluation; never auto-applied to live inference.",
        }
        with Path(a.output).open("x") as f:
            json.dump(result, f, indent=2)
            f.write("\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
