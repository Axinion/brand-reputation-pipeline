"""Regenerate dependency locks from pyproject, recording the official Linux CPU index."""

import subprocess
from pathlib import Path


def main():
    for name, extras in [
        ("requirements.lock", []),
        ("requirements-dev.lock", ["dev"]),
        ("requirements-test.lock", ["dev", "evaluation"]),
        ("requirements-worker.lock", ["dev", "nlp", "orchestration"]),
        ("requirements-worker-linux.lock", ["dev", "nlp", "orchestration"]),
    ]:
        args = ["uv", "pip", "compile", "pyproject.toml", "--python-version", "3.11", "-o", name]
        for extra in extras:
            args += ["--extra", extra]
        if "linux" in name:
            args += [
                "--python-platform",
                "x86_64-unknown-linux-gnu",
                "--torch-backend",
                "cpu",
                "--emit-index-url",
            ]
        subprocess.run(args, check=True)
        if "linux" in name:
            p = Path(name)
            s = p.read_text()
            index = "--extra-index-url https://download.pytorch.org/whl/cpu\n"
            if index not in s:
                p.write_text(index + s)


if __name__ == "__main__":
    main()
