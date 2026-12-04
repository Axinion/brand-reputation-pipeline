"""CPU model comparison on identical authored inputs, separately from quality evaluation."""

import json
import platform
import resource
import statistics
import sys
import time
from pathlib import Path

from nlp.sentiment_engine import get_classifier
from pipeline.contracts import now_utc


def benchmark(output):
    import torch

    torch.set_num_threads(2)
    registry = json.loads(
        (Path(__file__).resolve().parents[1] / "nlp/model_registry.json").read_text()
    )
    results = {
        "execution_date": now_utc(),
        "platform": platform.platform(),
        "python": platform.python_version(),
        "device": "cpu",
        "torch_threads": 2,
        "concurrency": 1,
        "warmup": 1,
        "repeats": 3,
        "input_size": 24,
        "max_tokens": 256,
        "input_provenance": "24 repeats of three original synthetic strings, latency only",
        "models": {},
    }
    rows = [
        {
            "id": str(i),
            "normalized_text": [
                "The service is excellent and easy to use.",
                "The interface is broken after this update.",
                "A new series is listed in the catalog.",
            ][i % 3],
        }
        for i in range(24)
    ]
    for model_id, meta in registry.items():
        start = time.perf_counter()
        classifier = get_classifier(model_id, meta["revision"])
        load = time.perf_counter() - start
        batches = {}
        for size in (1, 8, 16):

            def inference():
                for i in range(0, len(rows), size):
                    classifier.predict(rows[i : i + size])

            inference()
            times = []
            for _ in range(3):
                start = time.perf_counter()
                inference()
                times.append(time.perf_counter() - start)
            batches[str(size)] = {
                "seconds": times,
                "median_seconds": statistics.median(times),
                "items_per_second": len(rows) / statistics.median(times),
            }
        rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        results["models"][model_id] = {
            "revision": meta["revision"],
            "version": classifier.version,
            "load_seconds_cached_weights": load,
            "parameters": sum(p.numel() for p in classifier.model.parameters()),
            "parameter_bytes": sum(
                p.numel() * p.element_size() for p in classifier.model.parameters()
            ),
            "process_cumulative_peak_rss_bytes": rss if sys.platform == "darwin" else rss * 1024,
            "batches": batches,
        }
    results["memory_limit"] = (
        "RSS is process cumulative high water mark; models coexist, so this is NOT isolated per-model RSS. Parameter bytes permit a comparable size measure. Cached loading excludes initial download."
    )
    Path(output).write_text(json.dumps(results, indent=2) + "\n")


if __name__ == "__main__":
    import argparse

    p = argparse.ArgumentParser()
    p.add_argument("--output", default="runtime/model-benchmark.json")
    a = p.parse_args()
    benchmark(a.output)
