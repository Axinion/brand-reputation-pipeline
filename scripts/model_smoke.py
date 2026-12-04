"""Real CPU model/ABSA smoke on original synthetic inputs only; no human quality claim."""

import json
import platform
import tempfile
import time
from contextlib import closing
from pathlib import Path

import database
from config import Settings
from nlp.aspects import get_extractor
from nlp.evaluator import evaluate
from nlp.sentiment_engine import get_classifier
from pipeline.runner import run


def smoke(output):
    import torch

    torch.set_num_threads(2)
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    started = time.perf_counter()
    root = Path(__file__).resolve().parents[1]
    comparison = evaluate(root / "evaluation/fixture.json", output / "overall", transformers=True)
    from evaluation.calibration import fit_development, score_development

    dev_path = output / "synthetic-dev-predictions.json"
    if dev_path.exists():
        raise FileExistsError("choose a fresh smoke destination")
    score_development(root / "evaluation/fixture.json", dev_path, synthetic_demo=True)
    dev = json.loads(dev_path.read_text())
    fitted = fit_development(dev["records"], min_coverage=1.0, min_class_support=1)
    (output / "synthetic-calibration.json").write_text(
        json.dumps(
            fitted
            | {"synthetic": True, "status": "software_smoke_only_not_an_operational_threshold"},
            indent=2,
        )
        + "\n"
    )
    for name, metrics in comparison["metrics"].items():
        if metrics["failed"] or metrics["missing"]:
            raise RuntimeError(f"overall smoke failed: {name}")
    extractor = get_extractor()
    texts = [
        "The price is high, but the picture quality is excellent. Customer support is slow.",
        "The user interface is easy to navigate, but the subscription price is terrible.",
        "Café prices are high. The picture quality is good 😊.",
    ]
    results = extractor(texts)
    if len(results) != len(texts) or not any(r["spans"] for r in results):
        raise RuntimeError("aspect model returned no spans on the smoke workload")
    model_id = next(
        k for k in comparison["manifest"]["timing"].values() if "twitter-roberta" in k["version"]
    )["version"].split("@")[0]
    registry = json.loads((root / "nlp/model_registry.json").read_text())
    classifier = get_classifier(model_id, registry[model_id]["revision"])
    with tempfile.TemporaryDirectory() as temp:
        settings = Settings(db_path=Path(temp) / "demo.db", output_dir=Path(temp) / "reports")
        first = run(settings, classifier=classifier, extractor=extractor)
        second = run(settings, classifier=classifier, extractor=extractor)
        assert first.current == second.current and first.aspects == second.aspects
        with closing(database.connect(settings.db_path, readonly=True)) as db:
            assert db.execute("PRAGMA foreign_key_check").fetchall() == []
            run_meta = json.loads(
                db.execute("SELECT metadata FROM runs WHERE id=?", (second.run_id,)).fetchone()[0]
            )
            assert run_meta["counts"]["inference_eligible"] == 0
            counts = {
                "mentions": db.execute("SELECT COUNT(*) FROM mentions_v2").fetchone()[0],
                "aspect_inference": db.execute("SELECT COUNT(*) FROM aspect_inference").fetchone()[
                    0
                ],
                "aspect_spans": db.execute("SELECT COUNT(*) FROM aspect_spans").fetchone()[0],
            }
    evidence = {
        "status": "passed",
        "platform": platform.platform(),
        "python": platform.python_version(),
        "torch": torch.__version__,
        "device": "cpu",
        "threads": 2,
        "seconds": time.perf_counter() - started,
        "weights_sha256": extractor.weights_sha256,
        "aspect_checkpoint": extractor.version,
        "data": "Original synthetic examples and authored fixture; no external source calls or human annotations",
        "texts": texts,
        "results": results,
        "idempotent_database_counts": counts,
        "aspect_status": second.aspect_status,
        "quality_status": "Domain precision/recall/F1 unvalidated; smoke checks runtime, spans, persistence and repeat behavior only",
    }
    (output / "model-smoke.json").write_text(json.dumps(evidence, indent=2, allow_nan=False) + "\n")
    print(
        json.dumps(
            {
                "status": "passed",
                "device": "cpu",
                "aspect_spans": sum(len(r["spans"]) for r in results),
                "database_counts": counts,
            }
        )
    )
    return evidence


if __name__ == "__main__":
    import argparse

    p = argparse.ArgumentParser()
    p.add_argument("--output", default="runtime/model-smoke")
    a = p.parse_args()
    smoke(a.output)
