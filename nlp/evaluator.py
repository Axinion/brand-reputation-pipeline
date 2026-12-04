"""Frozen evaluation, full-population coverage and explicit undefined metrics."""

import json
import math
import random
from collections import Counter
from pathlib import Path

from pipeline.contracts import LABELS, stable_id


def _map_stars_to_label(stars, source="app_review", source_detail="google_play"):
    if (
        source != "app_review"
        or source_detail not in {"google_play", "app_store"}
        or isinstance(stars, bool)
    ):
        return None
    try:
        s = float(stars)
    except (ValueError, TypeError):
        return None
    if not s.is_integer() or not 1 <= s <= 5:
        return None
    return "NEGATIVE" if s <= 2 else "NEUTRAL" if s == 3 else "POSITIVE"


def ratio(a, b):
    return a / b if b else None


def compute_metrics(rows):
    if hasattr(rows, "to_dict"):
        rows = rows.to_dict("records")
    rows = list(rows)
    if any(
        r["true_label"] not in LABELS
        or r.get("predicted_label") not in (*LABELS, "ABSTAIN", "ERROR", None)
        for r in rows
    ):
        raise ValueError("invalid evaluation labels")
    n = len(rows)
    accepted = [r for r in rows if r.get("predicted_label") in LABELS]
    correct = sum(r["true_label"] == r.get("predicted_label") for r in rows)
    per_class = {}
    for label in LABELS:
        tp = sum(r["true_label"] == r.get("predicted_label") == label for r in rows)
        support = sum(r["true_label"] == label for r in rows)
        predicted = sum(r.get("predicted_label") == label for r in rows)
        per_class[label] = {
            "precision": ratio(tp, predicted),
            "recall": ratio(tp, support),
            "f1": ratio(2 * tp, support + predicted),
            "support": support,
        }
    f1 = [v["f1"] for v in per_class.values() if v["f1"] is not None]
    recall = [v["recall"] for v in per_class.values() if v["recall"] is not None]
    return {
        "n": n,
        "accuracy": ratio(correct, n),
        "accepted_accuracy": ratio(correct, len(accepted)),
        "macro_f1": sum(f1) / len(f1) if f1 else None,
        "weighted_f1": sum((v["f1"] or 0) * v["support"] for v in per_class.values()) / n
        if n
        else None,
        "balanced_accuracy": sum(recall) / len(recall) if recall else None,
        "coverage": ratio(len(accepted), n),
        "abstention_rate": ratio(sum(r.get("predicted_label") == "ABSTAIN" for r in rows), n),
        "missing": sum(r.get("predicted_label") is None for r in rows),
        "failed": sum(r.get("predicted_label") == "ERROR" for r in rows),
        "per_class": per_class,
        "labels": list(LABELS),
        "prediction_columns": [*LABELS, "ABSTAIN", "ERROR", "MISSING"],
        "confusion_matrix": [
            [
                sum(
                    r["true_label"] == t and (r.get("predicted_label") or "MISSING") == p
                    for r in rows
                )
                for p in (*LABELS, "ABSTAIN", "ERROR", "MISSING")
            ]
            for t in LABELS
        ],
    }


def calibration(rows, bins=10):
    if bins < 1:
        raise ValueError("bins must be positive")
    eligible = [r for r in rows if r.get("probabilities")]
    if not eligible:
        return {"n": 0, "ece": None, "brier": None, "reliability": [], "risk_coverage": []}
    for r in eligible:
        p = r["probabilities"]
        if (
            set(p) != set(LABELS)
            or any(not math.isfinite(v) or not 0 <= v <= 1 for v in p.values())
            or abs(sum(p.values()) - 1) > 1e-5
        ):
            raise ValueError("invalid calibration probabilities")
    reliability = []
    for b in range(bins):
        group = [
            r for r in eligible if min(int(max(r["probabilities"].values()) * bins), bins - 1) == b
        ]
        if group:
            confidence = sum(max(r["probabilities"].values()) for r in group) / len(group)
            accuracy = sum(
                max(r["probabilities"], key=r["probabilities"].get) == r["true_label"]
                for r in group
            ) / len(group)
            reliability.append(
                {
                    "lower": b / bins,
                    "upper": (b + 1) / bins,
                    "n": len(group),
                    "confidence": confidence,
                    "accuracy": accuracy,
                }
            )
    ordered = sorted(eligible, key=lambda r: max(r["probabilities"].values()), reverse=True)
    return {
        "n": len(eligible),
        "ece": sum(x["n"] * abs(x["confidence"] - x["accuracy"]) for x in reliability)
        / len(eligible),
        "brier": sum(
            sum(
                (r["probabilities"][label] - int(r["true_label"] == label)) ** 2 for label in LABELS
            )
            for r in eligible
        )
        / len(eligible),
        "reliability": reliability,
        "risk_coverage": [
            {
                "coverage": i / len(ordered),
                "risk": 1
                - sum(
                    max(r["probabilities"], key=r["probabilities"].get) == r["true_label"]
                    for r in ordered[:i]
                )
                / i,
            }
            for i in range(1, len(ordered) + 1)
        ],
    }


def validate_splits(rows):
    seen = {}
    for row in rows:
        if (
            row.get("split") not in {"train", "dev", "test"}
            or row.get("true_label") not in LABELS
            or not row.get("text")
        ):
            raise ValueError("invalid frozen dataset")
        for key in ("cluster_id", "native_id"):
            identity = row.get(key)
            if not identity:
                raise ValueError("cluster and native identity required")
            composite = (key, identity)
            if composite in seen and seen[composite] != row["split"]:
                raise ValueError("split leakage")
            seen[composite] = row["split"]
        fingerprint = stable_id(row["text"].casefold().strip())
        if ("text", fingerprint) in seen and seen[("text", fingerprint)] != row["split"]:
            raise ValueError("duplicate text leakage")
        seen[("text", fingerprint)] = row["split"]
    if not all(any(r["split"] == s for r in rows) for s in ("train", "dev", "test")):
        raise ValueError("train/dev/test must be nonempty")


def paired_bootstrap(rows_a, rows_b, seed=42, repeats=500):
    if [r["id"] for r in rows_a] != [r["id"] for r in rows_b]:
        raise ValueError("paired IDs differ")
    if not rows_a:
        return {
            "n": 0,
            "accuracy_delta": None,
            "accuracy_delta_ci95": None,
            "macro_f1_delta_ci95": None,
        }
    clusters = sorted(set(r["cluster_id"] for r in rows_a))
    rng = random.Random(seed)
    groups = {k: [i for i, r in enumerate(rows_a) if r["cluster_id"] == k] for k in clusters}
    differences = []
    f1 = []
    for _ in range(repeats):
        indices = [i for k in rng.choices(clusters, k=len(clusters)) for i in groups[k]]
        a = compute_metrics([rows_a[i] for i in indices])
        b = compute_metrics([rows_b[i] for i in indices])
        differences.append(a["accuracy"] - b["accuracy"])
        f1.append(a["macro_f1"] - b["macro_f1"])

    def interval(values):
        values = sorted(values)
        return [values[int(0.025 * repeats)], values[min(repeats - 1, int(0.975 * repeats))]]

    return {
        "n": len(rows_a),
        "clusters": len(clusters),
        "seed": seed,
        "repeats": repeats,
        "accuracy_delta": compute_metrics(rows_a)["accuracy"] - compute_metrics(rows_b)["accuracy"],
        "accuracy_delta_ci95": interval(differences),
        "macro_f1_delta_ci95": interval(f1),
    }


def evaluate(dataset_path, output_dir, transformers=False):
    import csv
    import hashlib
    import platform
    import time

    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import make_pipeline

    from nlp.sentiment_engine import DemoClassifier, get_classifier, infer_mentions
    from pipeline.contracts import now_utc

    data = json.loads(Path(dataset_path).read_text())
    rows = data["records"]
    validate_splits(rows)
    train = [r for r in rows if r["split"] == "train"]
    test = [r for r in rows if r["split"] == "test"]
    dev = [r for r in rows if r["split"] == "dev"]
    if data.get("synthetic") is not True and any(r.get("synthetic") for r in rows):
        raise ValueError("synthetic data excluded from live evaluation")
    majority = Counter(r["true_label"] for r in train).most_common(1)[0][0]
    if len(set(r["true_label"] for r in train)) < 2:
        raise ValueError("supervised baseline requires multiple training classes")
    candidates = {}
    dev_scores = {}
    for weight in (None, "balanced"):
        model = make_pipeline(
            TfidfVectorizer(ngram_range=(1, 2)),
            LogisticRegression(class_weight=weight, random_state=42, max_iter=1000),
        )
        model.fit([r["text"] for r in train], [r["true_label"] for r in train])
        probs = model.predict_proba([r["text"] for r in dev])
        labels = model.classes_
        scored = [
            r | {"predicted_label": labels[max(range(len(p)), key=lambda i: p[i])]}
            for r, p in zip(dev, probs, strict=True)
        ]
        dev_scores[str(weight)] = compute_metrics(scored)["macro_f1"]
        candidates[str(weight)] = model
    chosen = max(dev_scores, key=dev_scores.get)
    linear = candidates[chosen]
    predictions = {}
    costs = {}
    for name in ("train_majority", "tfidf_logistic", "synthetic_stub") + (
        ("binary_sst2", "three_class_roberta") if transformers else ()
    ):
        start = time.perf_counter()
        if name == "train_majority":
            result = [
                r
                | {
                    "predicted_label": majority,
                    "probabilities": {label: float(label == majority) for label in LABELS},
                }
                for r in test
            ]
            version = "train-majority-v1"
        elif name == "tfidf_logistic":
            prob = linear.predict_proba([r["text"] for r in test])
            labs = linear.classes_
            result = [
                r
                | {
                    "predicted_label": labs[max(range(len(p)), key=lambda i: p[i])],
                    "probabilities": {
                        label: float(p[list(labs).index(label)]) if label in labs else 0.0
                        for label in LABELS
                    },
                }
                for r, p in zip(test, prob, strict=True)
            ]
            version = "tfidf-logistic-seed42-weight=" + chosen
        else:
            if name == "synthetic_stub":
                if data.get("synthetic") is not True:
                    continue
                classifier = DemoClassifier()
            else:
                registry = json.loads(
                    (Path(__file__).resolve().parent / "model_registry.json").read_text()
                )
                model_id = next(
                    k for k in registry if ("distilbert" in k) == (name == "binary_sst2")
                )
                classifier = get_classifier(model_id, registry[model_id]["revision"])
            # Historical binary heuristic is preserved as a separately identified baseline.
            threshold = 0.75 if name == "binary_sst2" else 0.0
            pp, _ = infer_mentions(
                [{"id": r["id"], "normalized_text": r["text"]} for r in test],
                classifier,
                threshold=threshold,
            )
            result = [
                r
                | {
                    "predicted_label": p.label,
                    "probabilities": p.probabilities,
                    "truncated": p.truncated,
                }
                for r, p in zip(test, pp, strict=True)
            ]
            version = classifier.version
        if name == "binary_sst2":
            predictions["binary_sst2_legacy_heuristic"] = [
                r
                | {
                    "predicted_label": "NEUTRAL"
                    if r["predicted_label"] == "ABSTAIN"
                    else r["predicted_label"],
                    "probabilities": {},
                }
                for r in result
            ]
        costs[name] = {"seconds_including_load": time.perf_counter() - start, "version": version}
        predictions[name] = result
    metrics = {
        k: compute_metrics(v)
        | {
            "calibration": calibration(v),
            "by_source": {
                s: compute_metrics([r for r in v if r["source"] == s])
                for s in sorted(set(r["source"] for r in v))
            },
            "by_language": {
                s: compute_metrics([r for r in v if r.get("language", "en") == s])
                for s in sorted(set(r.get("language", "en") for r in v))
            },
            "error_slices": {
                s: compute_metrics([r for r in v if s in r.get("slices", [])])
                for s in (
                    "neutral",
                    "mixed",
                    "sarcasm",
                    "negation",
                    "short",
                    "long",
                    "source_shift",
                    "unsupported_language",
                )
            },
        }
        for k, v in predictions.items()
    }
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    manifest = {
        "dataset_sha256": hashlib.sha256(Path(dataset_path).read_bytes()).hexdigest(),
        "seed": 42,
        "execution_date": now_utc(),
        "platform": platform.platform(),
        "python": platform.python_version(),
        "synthetic": data.get("synthetic", False),
        "provenance": data.get("provenance"),
        "label_source": data.get(
            "label_source",
            "synthetic authorship" if data.get("synthetic") else "unverified legacy manual labels",
        ),
        "population": data.get("population"),
        "split_ids": {
            s: [r["id"] for r in rows if r["split"] == s] for s in ("train", "dev", "test")
        },
        "development_scores": dev_scores,
        "selected_weight": chosen,
        "timing": costs,
        "threshold": {
            "three_class": 0,
            "binary": 0.75,
            "note": "binary historical setting; no threshold optimized on test",
        },
    }
    output = {
        "manifest": manifest,
        "metrics": metrics,
        "paired_comparison": {
            k: paired_bootstrap(v, predictions["train_majority"])
            for k, v in predictions.items()
            if k != "train_majority"
        },
    }
    (out / "metrics.json").write_text(json.dumps(output, indent=2, allow_nan=False) + "\n")
    # Per-example text stays private in ignored runtime output; public release contains metrics only.
    (out / "predictions.json").write_text(json.dumps(predictions, indent=2, allow_nan=False) + "\n")
    with (out / "summary.csv").open("w") as f:
        writer = csv.writer(f)
        writer.writerow(["model", "n", "accuracy", "macro_f1", "coverage"])
        for k, v in metrics.items():
            writer.writerow([k, v["n"], v["accuracy"], v["macro_f1"], v["coverage"]])
    (out / "model-card.md").write_text(
        "# Executed evaluation\n\n"
        + json.dumps(manifest, indent=2)
        + "\n\nSee metrics.json for measured results. Synthetic results test implementation only. Legacy labels have unverified provenance. No fine-tuning performed. ABSA evaluation requires human aspect annotations.\n"
    )
    try:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt

        fig, ax = plt.subplots()
        ax.plot([0, 1], [0, 1], linestyle="--", label="ideal")
        for k, v in metrics.items():
            points = v["calibration"]["reliability"]
            ax.plot(
                [x["confidence"] for x in points],
                [x["accuracy"] for x in points],
                marker="o",
                label=k,
            )
        ax.set(
            xlabel="Confidence (10 equal-width bins)", ylabel="Accuracy", xlim=(0, 1), ylim=(0, 1)
        )
        ax.legend()
        fig.savefig(out / "reliability.png")
        plt.close(fig)
    except ImportError:
        pass
    return output
