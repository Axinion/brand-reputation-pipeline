"""Execute reproducible local gates with command/exit-code evidence (no network or secrets)."""

import json
import os
import subprocess
import sys
import time
from pathlib import Path


def verify():
    root = Path(__file__).resolve().parents[1]
    evidence = root / "docs/evidence"
    evidence.mkdir(exist_ok=True)
    py = sys.executable
    commands = [
        ("lint", [py, "-m", "ruff", "check", "."]),
        ("format", [py, "-m", "ruff", "format", "--check", "."]),
        ("typecheck", [py, "-m", "mypy", "config.py", "pipeline/contracts.py"]),
        ("dependency-consistency", [py, "-m", "pip", "check"]),
        (
            "tests",
            [
                py,
                "-m",
                "pytest",
                "--cov=config",
                "--cov=database",
                "--cov=pipeline",
                "--cov=analytics",
                "--cov=api",
                "--cov=nlp.evaluator",
                "--cov=nlp.sentiment_engine",
                "--cov=nlp.aspects",
                "--cov=evaluation",
                "--cov=scrapers",
                "--cov=reports.report_generator",
                "--cov=reports.render_template",
                "--cov-report=term-missing",
                "--cov-report=json:runtime/coverage.json",
                "--cov-report=xml:coverage.xml",
            ],
        ),
        ("demo", [py, "-m", "pipeline.cli", "demo"]),
        ("demo-repeat", [py, "-m", "pipeline.cli", "demo"]),
        (
            "fixture-evaluation",
            [py, "-m", "pipeline.cli", "evaluate", "--output", "runtime/evaluation/final-fixture"],
        ),
    ]
    results = []
    env = os.environ | {
        "MPLCONFIGDIR": "/tmp/brp-mpl",
        "HF_HUB_OFFLINE": "1",
        "TRANSFORMERS_OFFLINE": "1",
    }
    for name, cmd in commands:
        start = time.perf_counter()
        r = subprocess.run(cmd, cwd=root, env=env, capture_output=True, text=True, timeout=180)
        (evidence / (name + ".txt")).write_text(r.stdout + r.stderr)
        results.append(
            {
                "name": name,
                "argv": cmd,
                "cwd": str(root),
                "exit_code": r.returncode,
                "seconds": time.perf_counter() - start,
                "log": f"docs/evidence/{name}.txt",
            }
        )
        print(name, r.returncode, flush=True)
    (evidence / "verification-commands.json").write_text(json.dumps(results, indent=2) + "\n")
    return any(r["exit_code"] for r in results)


if __name__ == "__main__":
    raise SystemExit(verify())
