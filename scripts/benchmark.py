"""Fixed synthetic workload, real measured durations. Run as python -m scripts.benchmark."""

import json
import platform
import resource
import statistics
import subprocess
import sys
import tempfile
import time
import tracemalloc
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from fastapi.testclient import TestClient

from analytics.aggregator import aggregate_period
from api.main import create_app
from config import Settings
from nlp.sentiment_engine import DemoClassifier, infer_mentions
from pipeline.contracts import now_utc
from pipeline.runner import run
from scrapers.normalizer import clean_text


def measure(function, repeats=5):
    function()  # one unmeasured warmup
    values = []
    tracemalloc.start()
    for _ in range(repeats):
        start = time.perf_counter()
        function()
        values.append(time.perf_counter() - start)
    peak = tracemalloc.get_traced_memory()[1]
    tracemalloc.stop()
    return {
        "wall_seconds": values,
        "median_seconds": statistics.median(values),
        "peak_python_bytes": peak,
        "warmup": 1,
        "repeats": repeats,
    }


def benchmark(output):
    texts = [
        "The service is good! Café 😊",
        "A bad broken interface!",
        "A neutral catalog listing.",
    ] * 1000
    rows = [{"id": str(i), "normalized_text": t} for i, t in enumerate(texts)]
    legacy = {}
    source = subprocess.check_output(
        ["git", "show", "b4a9ca1c5b81daf6044a4e41c28ccce0750d6512:scrapers/normalizer.py"],
        text=True,
    )
    exec(compile(source, "legacy-normalizer", "exec"), legacy)
    results = {
        "metadata": {
            "execution_date": now_utc(),
            "platform": platform.platform(),
            "machine": platform.machine(),
            "processor": platform.processor(),
            "python": platform.python_version(),
            "logical_cpus": __import__("os").cpu_count(),
            "model": "synthetic-lexicon-v1",
            "workload": "3000 authored synthetic strings; no real-model quality/SLA claim",
            "cold_warm": "normalization/inference warm; demo first run cold DB; API warmed in-process ASGI, no TCP/TLS",
            "concurrency": 4,
        },
        "normalization_before": measure(lambda: [legacy["clean_text"](t) for t in texts]),
        "normalization_after": measure(lambda: [clean_text(t) for t in texts]),
        "inference_batches": {
            str(batch): measure(lambda: infer_mentions(rows, DemoClassifier(), batch_size=batch))
            for batch in (1, 16, 64)
        },
        "aggregation": measure(
            lambda: aggregate_period([{"source": "fixture", "label": "POSITIVE"}] * 3000)
        ),
    }
    with tempfile.TemporaryDirectory() as tmp:
        cfg = Settings(db_path=Path(tmp) / "demo.db", output_dir=Path(tmp) / "reports")
        start = time.perf_counter()
        run(cfg)
        results["demo_cold_seconds"] = time.perf_counter() - start
        results["demo_rerun"] = measure(lambda: run(cfg), repeats=5)
        with TestClient(create_app(cfg)) as client:
            for _ in range(10):
                assert client.get("/v1/summary").status_code == 200

            def request(_):
                start = time.perf_counter()
                response = client.get("/v1/summary")
                assert response.status_code == 200
                return (time.perf_counter() - start) * 1000

            with ThreadPoolExecutor(max_workers=4) as pool:
                latencies = list(pool.map(request, range(100)))
            ordered = sorted(latencies)
            results["api"] = {
                "requests": 100,
                "concurrency": 4,
                "warmup": 10,
                "p50_ms": statistics.median(latencies),
                "p95_ms": ordered[94],
                "raw_ms": latencies,
            }
    for name in ("normalization_before", "normalization_after", "aggregation"):
        results[name]["items"] = 3000
        results[name]["items_per_second"] = 3000 / results[name]["median_seconds"]
    rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    results["process_peak_rss_bytes"] = rss if sys.platform == "darwin" else rss * 1024
    results["peak_memory_note"] = (
        "OS process high water mark includes imports and all stages; tracemalloc is Python allocations only, not native ML memory."
    )
    Path(output).parent.mkdir(parents=True, exist_ok=True)
    Path(output).write_text(json.dumps(results, indent=2) + "\n")
    return results


if __name__ == "__main__":
    import argparse

    p = argparse.ArgumentParser()
    p.add_argument("--output", default="runtime/benchmark.json")
    a = p.parse_args()
    benchmark(a.output)
    print(a.output)
