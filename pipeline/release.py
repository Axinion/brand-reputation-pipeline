"""Prepare an immutable, aggregate-only synthetic deployment bundle; never deploy it."""

import hashlib
import json
import re
import shutil
import sqlite3
import subprocess
from contextlib import closing
from pathlib import Path, PurePosixPath

import database
from pipeline.contracts import ReportSummary
from pipeline.publication import snapshot

ROOT = Path(__file__).resolve().parents[1]
RESOURCE_FILES = {
    "demo.json",
    "fixture.json",
    "model_registry.json",
    "aspect_registry.json",
    "base_image.json",
}


def sha256(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def prepare(summary_path, destination, source_root=None):
    summary = ReportSummary.model_validate_json(Path(summary_path).read_text())
    if summary.mode != "demo":
        raise PermissionError(
            "release preparation currently supports synthetic demo snapshots only; live data requires a separate approved release"
        )
    source_root = Path(source_root).resolve() if source_root else ROOT
    if not (source_root / "pyproject.toml").is_file():
        raise ValueError("release preparation requires a source checkout; pass --source-root")
    base = json.loads(Path(__file__).with_name("base_image.json").read_text())
    if not re.fullmatch(r"python:3\.11-slim@sha256:[a-f0-9]{64}", base["reference"]):
        raise ValueError("untrusted base image reference")
    destination = Path(destination)
    if destination.exists():
        raise FileExistsError("release destination exists; choose a new path")
    destination.mkdir(parents=True)
    snapshot(summary_path, destination / "snapshot.db")
    # A standalone read-only image cannot create WAL shared-memory files in /app.
    with closing(sqlite3.connect(destination / "snapshot.db")) as db:
        db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        mode = db.execute("PRAGMA journal_mode=DELETE").fetchone()[0]
        if mode != "delete" or db.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise ValueError("snapshot integrity failure")
    source = destination / "source"
    source.mkdir()
    for name in ("config.py", "database.py", "pyproject.toml", "requirements.lock"):
        shutil.copyfile(source_root / name, source / name)
    for name in ("api", "pipeline", "scrapers", "nlp", "analytics", "reports", "evaluation"):
        for path in (source_root / name).rglob("*"):
            if path.is_symlink():
                raise ValueError("source symlinks are not permitted in release bundles")
            if path.is_file() and (path.suffix in {".py", ".html"} or path.name in RESOURCE_FILES):
                relative = path.relative_to(source_root)
                target = source / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(path, target)
    # No private/approved permissions manifest, raw CSV/DB, model weights or credentials are copied.
    dockerfile = f"""FROM {base["reference"]}
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 DB_PATH=/app/snapshot.db MODE=demo
WORKDIR /app
COPY source/ ./
RUN python -m pip install -r requirements.lock && python -m pip install . -c requirements.lock && useradd --uid 10001 --create-home appuser
COPY snapshot.db ./snapshot.db
RUN chmod 0444 /app/snapshot.db
USER 10001:10001
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health/live',timeout=3)"
CMD ["uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "8000"]
"""
    (destination / "Dockerfile").write_text(dockerfile)
    (destination / ".dockerignore").write_text(".env*\n__pycache__/\n*.pyc\n")
    (destination / "summary.json").write_text(summary.model_dump_json(indent=2) + "\n")
    try:
        commit = subprocess.check_output(
            ["git", "rev-parse", "HEAD"],
            cwd=source_root,
            text=True,
            stderr=subprocess.DEVNULL,
            timeout=5,
        ).strip()
    except (OSError, subprocess.SubprocessError):
        commit = "unknown"
    files = {
        str(path.relative_to(destination)): sha256(path)
        for path in sorted(destination.rglob("*"))
        if path.is_file()
    }
    manifest = {
        "schema_version": 1,
        "status": "prepared_not_approved_or_deployed",
        "source_commit": commit,
        "mode": "demo",
        "run_id": summary.run_id,
        "base_image": base["reference"],
        "model_checkpoint": summary.model_checkpoint,
        "raw_mentions": 0,
        "uid": 10001,
        "files": files,
        "owner_gates": [
            "Approve target account/service and explicit public deployment",
            "Code license intentionally undecided; owner retains that decision",
            "Live source permissions remain pending; this bundle contains only synthetic aggregates",
        ],
        "commands": {
            "verify": "brand-pipeline verify-release --directory .",
            "build": "docker build -t brand-reputation:review .",
            "local_run": "docker run --rm -p 127.0.0.1:8000:8000 brand-reputation:review",
        },
    }
    (destination / "release-manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    verify(destination)
    return manifest


def verify(directory):
    directory = Path(directory).resolve()
    manifest = json.loads((directory / "release-manifest.json").read_text())
    if manifest.get("schema_version") != 1 or manifest.get("mode") != "demo":
        raise ValueError("unsupported release bundle")
    for name, digest in manifest["files"].items():
        relative = PurePosixPath(name)
        target = (directory / name).resolve()
        if (
            relative.is_absolute()
            or ".." in relative.parts
            or not target.is_relative_to(directory)
            or not target.is_file()
            or (directory / name).is_symlink()
        ):
            raise ValueError("unsafe release path")
        if sha256(target) != digest:
            raise ValueError("release file hash mismatch")
    actual = {
        str(path.relative_to(directory))
        for path in directory.rglob("*")
        if path.is_file() and path.name != "release-manifest.json"
    }
    if actual != set(manifest["files"]):
        raise ValueError("unexpected file in release bundle")
    with closing(database.connect(directory / "snapshot.db", readonly=True)) as db:
        if db.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise ValueError("invalid snapshot")
        for table in (
            "mentions_v2",
            "predictions_v2",
            "aspects_v2",
            "aspect_inference",
            "aspect_spans",
        ):
            if db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]:
                raise ValueError("private rows present in release")
        summary = ReportSummary.model_validate_json(
            db.execute("SELECT summary FROM snapshots").fetchone()[0]
        )
        if summary.mode != "demo" or summary.run_id != manifest["run_id"]:
            raise ValueError("snapshot manifest mismatch")
    return {
        "status": "verified",
        "run_id": manifest["run_id"],
        "files": len(manifest["files"]),
        "raw_rows": 0,
        "deployed": False,
    }
