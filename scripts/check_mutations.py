"""Deliberately break safeguards one at a time; restore exact original bytes in finally."""

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path


def main():
    root = Path(__file__).resolve().parents[1]
    cases = [
        (
            "unicode_preservation",
            "scrapers/normalizer.py",
            "    parser = _Text()",
            '    text = text.encode("ascii", "ignore").decode("ascii")\n    parser = _Text()',
            "tests/unit/test_contracts.py::test_unicode",
        ),
        (
            "brand_isolation",
            "pipeline/contracts.py",
            '"mention-v2", self.brand.casefold(),',
            '"mention-v2", "all-brands",',
            "tests/unit/test_contracts.py::test_storage",
        ),
        (
            "html_autoescape",
            "reports/render_template.py",
            'autoescape=select_autoescape(["html"])',
            "autoescape=False",
            "tests/unit/test_analytics_reports.py::test_safe_report",
        ),
        (
            "public_mutation_disabled",
            "api/main.py",
            "    return app",
            '    @app.post("/run")\n    def unsafe_trigger():\n        return {"status":"started"}\n    return app',
            "tests/integration/test_pipeline_api.py::test_end_to_end_repeat_and_api",
        ),
    ]
    outcomes = []
    for name, file, old, new, test in cases:
        path = root / file
        original = path.read_bytes()
        before = hashlib.sha256(original).hexdigest()
        try:
            source = original.decode()
            if source.count(old) != 1:
                raise RuntimeError("mutation target is not unique")
            path.write_text(source.replace(old, new))
            r = subprocess.run(
                [sys.executable, "-B", "-m", "pytest", "-q", "-p", "no:cacheprovider", test],
                cwd=root,
                env=os.environ | {"PYTHONDONTWRITEBYTECODE": "1"},
                capture_output=True,
                text=True,
                timeout=60,
            )
            outcomes.append(
                {
                    "safeguard": name,
                    "target": file,
                    "test": test,
                    "pytest_exit_code": r.returncode,
                    "expected_failure_observed": r.returncode == 1,
                }
            )
        finally:
            path.write_bytes(original)
            if hashlib.sha256(path.read_bytes()).hexdigest() != before:
                raise RuntimeError("source restoration failed")
    out = root / "docs/evidence/mutation-checks.json"
    out.write_text(
        json.dumps(
            {
                "scope": "Four explicit critical safeguard regressions, one at a time, exact byte restoration; subprocess outputs not published",
                "results": outcomes,
            },
            indent=2,
        )
        + "\n"
    )
    print(json.dumps(outcomes, indent=2))
    return not all(x["expected_failure_observed"] for x in outcomes)


if __name__ == "__main__":
    raise SystemExit(main())
