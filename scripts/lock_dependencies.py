"""Regenerate dependency locks from pyproject, using the reviewed official Linux CPU wheel."""

import subprocess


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
            # A reviewed direct wheel avoids index-discovery ambiguity and pins CPU content.
            args += ["requirements-linux-cpu.in", "--python-platform", "x86_64-unknown-linux-gnu"]
        subprocess.run(args, check=True)



if __name__ == "__main__":
    main()
