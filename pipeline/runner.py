"""Single writer, versioned inference, truthful run metadata, atomic last-good snapshots."""

import json
import logging
import os
import subprocess
import tempfile
import time
from collections import Counter
from pathlib import Path
from uuid import uuid4

from filelock import FileLock, Timeout
from pydantic import ValidationError

import database
from nlp.sentiment_engine import DemoClassifier, get_classifier, infer_mentions, inference_version
from pipeline.contracts import Mention, now_utc, stable_id, utc
from pipeline.permissions import enforce_live_permissions
from reports.render_template import render_summary
from reports.report_generator import build_summary

logger = logging.getLogger("brand_pipeline")


def atomic_write(path, content):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(dir=path.parent, prefix=".pending-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(content)
            f.flush()
            os.fsync(f.fileno())
        os.replace(name, path)
    finally:
        if os.path.exists(name):
            os.unlink(name)


def code_version():
    import hashlib

    root = Path(__file__).resolve().parents[1]
    digest = hashlib.sha256()
    for path in sorted(
        p
        for name in (
            "config.py",
            "database.py",
            "pipeline",
            "nlp",
            "analytics",
            "scrapers",
            "api",
            "reports",
        )
        for p in ([root / name] if (root / name).is_file() else (root / name).rglob("*"))
        if p.is_file() and p.suffix in {".py", ".html", ".json"} and p.name not in {"metrics.json"}
    ):
        digest.update(str(path.relative_to(root)).encode())
        digest.update(path.read_bytes())
    try:
        commit = subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=root, stderr=subprocess.DEVNULL, text=True, timeout=5
        ).strip()
    except (OSError, subprocess.SubprocessError):
        commit = "unknown"
    return commit + ":source-sha256=" + digest.hexdigest()


def run(
    settings,
    as_of="2026-12-03T00:00:00Z",
    input_path=None,
    classifier=None,
    fail_stage=None,
    rebuild=False,
    extractor=None,
):
    as_of = utc(as_of)
    settings.db_path.parent.mkdir(parents=True, exist_ok=True)
    lock = FileLock(str(settings.db_path) + ".writer.lock", timeout=0)
    try:
        lock.acquire()
    except Timeout as exc:
        raise RuntimeError("writer_busy") from exc
    run_id = str(uuid4())
    start = time.perf_counter()
    counts = Counter()
    source_status = {}
    stage_durations = {}
    try:
        database.init_db(settings.db_path)
        config_hash = stable_id(settings.model_dump(mode="json"))
        with database.transaction(settings.db_path) as db:
            # OS lock acquisition establishes there is no other active writer. Interrupted runs are abandoned.
            db.execute(
                "UPDATE runs SET status='failed',ended_at=?,error_code='interrupted_writer' WHERE status='running'",
                (now_utc(),),
            )
            db.execute(
                "INSERT INTO runs(id,brand,started_at,status,mode,model_version,config_hash,code_version) VALUES(?,?,?,'running',?,?,?,?)",
                (
                    run_id,
                    settings.brand.casefold(),
                    now_utc(),
                    settings.mode,
                    stable_id(settings.model_id, settings.model_revision, settings.threshold),
                    config_hash,
                    code_version(),
                ),
            )
        permission_evidence = (
            enforce_live_permissions(settings, input_path) if settings.mode == "live" else []
        )
        # Model initialization happens before holding a write transaction.
        backend = classifier or (
            DemoClassifier()
            if settings.mode == "demo"
            else get_classifier(
                settings.model_id, settings.model_revision, settings.device, settings.max_tokens
            )
        )
        if extractor is None and settings.aspects_enabled:
            from nlp.aspects import get_extractor

            extractor = get_extractor(settings.device, settings.max_tokens)
        version = inference_version(backend, settings.threshold, extractor)
        if settings.mode == "live" and isinstance(backend, DemoClassifier):
            raise ValueError("synthetic model prohibited in live mode")
        with database.transaction(settings.db_path) as db:
            db.execute("UPDATE runs SET model_version=? WHERE id=?", (version, run_id))
        raw = []
        if settings.mode == "demo":
            raw = json.loads((Path(__file__).parent / "fixtures/demo.json").read_text())
            source_status["fixture"] = {
                "status": "complete",
                "ingested": len(raw),
                "synthetic": True,
            }
        elif input_path:
            if not settings.data_rights_confirmed:
                raise ValueError("approved import requires DATA_RIGHTS_CONFIRMED=true")
            raw = json.loads(Path(input_path).read_text())
            source_status["approved_import"] = {"status": "complete", "ingested": len(raw)}
        elif "news" in settings.enabled_sources:
            from scrapers.news_scraper import fetch_news

            result = fetch_news(settings.brand, as_of, settings.source_limit)
            raw = result.records
            source_status["news"] = {
                "status": result.status,
                "error_code": result.error_code,
                "ingested": len(raw),
                "limited": result.limited,
                "pages": result.pages,
            }
        else:
            source_status["news"] = {
                "status": "disabled",
                "error_code": "source_not_enabled",
                "ingested": 0,
            }
        if not isinstance(raw, list):
            raise ValueError("input must be a list")
        stage_durations["ingestion"] = time.perf_counter() - start
        counts["ingested"] = len(raw)
        valid = []
        events = []
        for i, r in enumerate(raw):
            source = r.get("source", "unknown") if isinstance(r, dict) else "unknown"
            if not isinstance(source, str):
                source = "unknown"
            try:
                m = Mention(**(r | {"brand": settings.brand}))
                if m.synthetic != (settings.mode == "demo"):
                    raise ValueError("synthetic_mode_mismatch")
                if m.timestamp >= as_of:
                    raise ValueError("future_or_outside_as_of")
                valid.append((i, m))
            except (ValidationError, ValueError, TypeError) as error:
                if isinstance(error, ValidationError):
                    detail = error.errors(include_input=False, include_url=False)[0]
                    field = str(detail["loc"][0]) if detail["loc"] else "record"
                    field = field if field in Mention.model_fields else "record"
                    reason = f"{field}:{detail['type']}"
                else:
                    reason = (
                        str(error)
                        if str(error) in {"synthetic_mode_mismatch", "future_or_outside_as_of"}
                        else "malformed_record"
                    )
                events.append((run_id, i, source, "rejected", reason, None))
                counts["rejected"] += 1
                counts["rejected:" + reason] += 1
        stage_start = time.perf_counter()
        # All data/prediction/snapshot mutations succeed or roll back together.
        with database.transaction(settings.db_path) as db:
            for i, m in valid:
                status = database.store_mention(db, m)
                counts[status] += 1
                events.append((run_id, i, m.source, status, None, m.id))
            db.executemany("INSERT INTO ingestion_events VALUES(?,?,?,?,?,?)", events)
            if fail_stage == "store":
                raise RuntimeError("injected_store_failure")
            stage_durations["validation_storage"] = time.perf_counter() - stage_start
            stage_start = time.perf_counter()
            counts["inference_eligible"] = counts["inference_failed"] = counts[
                "inference_abstained"
            ] = 0
            last_id = ""
            while True:
                candidates = [
                    dict(r)
                    for r in db.execute(
                        """SELECT m.id,m.normalized_text,m.fingerprint,m.source FROM mentions_v2 m
                    LEFT JOIN predictions_v2 p ON m.id=p.mention_id AND p.model_version=? AND p.input_fingerprint=m.fingerprint
                    WHERE m.brand=? AND m.synthetic=? AND m.timestamp<? AND m.id>? AND (? OR p.mention_id IS NULL OR p.label='ERROR')
                    ORDER BY m.id LIMIT ?""",
                        (
                            version,
                            settings.brand.casefold(),
                            int(settings.mode == "demo"),
                            as_of,
                            last_id,
                            int(rebuild),
                            settings.batch_size,
                        ),
                    )
                ]
                if not candidates:
                    break
                last_id = candidates[-1]["id"]
                predictions, aspects = infer_mentions(
                    candidates,
                    backend,
                    settings.batch_size,
                    settings.threshold,
                    extractor=extractor,
                )
                counts["inference_eligible"] += len(candidates)
                counts["inference_failed"] += sum(p.label == "ERROR" for p in predictions)
                counts["inference_abstained"] += sum(p.label == "ABSTAIN" for p in predictions)
                database.store_predictions(
                    db,
                    predictions,
                    {r["id"]: r["fingerprint"] for r in candidates},
                    run_id,
                    aspects,
                )
            stage_durations["inference"] = time.perf_counter() - stage_start
            if (
                fail_stage == "model"
                or counts["inference_eligible"]
                and counts["inference_failed"] == counts["inference_eligible"]
            ):
                raise RuntimeError("model_stage_failed")
            stage_start = time.perf_counter()
            summary = build_summary(db, settings, run_id, version, as_of, source_status)
            summary.model_checkpoint = backend.version
            summary.aspect_status = {
                "enabled": extractor is not None,
                "extractor_version": getattr(extractor, "version", None),
                "independent_quality": "unvalidated_without_human_gold",
            }
            if extractor is not None:
                summary.aspect_status.update(
                    dict(
                        db.execute(
                            "SELECT COUNT(*) mentions_processed,SUM(status='empty') mentions_without_spans,SUM(json_extract(payload,'$.truncated')) truncated_mentions FROM aspect_inference a JOIN mentions_v2 m ON m.id=a.mention_id WHERE a.model_version=? AND m.brand=? AND m.synthetic=? AND m.timestamp>=? AND m.timestamp<?",
                            (
                                version,
                                settings.brand.casefold(),
                                int(settings.mode == "demo"),
                                summary.period_start,
                                summary.as_of,
                            ),
                        ).fetchone()
                    )
                )
                summary.aspect_status["span_counts"] = {
                    r["label"]: r["count"]
                    for r in db.execute(
                        "SELECT a.label,COUNT(*) count FROM aspect_spans a JOIN mentions_v2 m ON m.id=a.mention_id WHERE a.model_version=? AND m.brand=? AND m.synthetic=? AND m.timestamp>=? AND m.timestamp<? GROUP BY a.label",
                        (
                            version,
                            settings.brand.casefold(),
                            int(settings.mode == "demo"),
                            summary.period_start,
                            summary.as_of,
                        ),
                    )
                }
                summary.limitations = [
                    s for s in summary.limitations if not s.startswith("Missing days remain gaps.")
                ] + [
                    "Missing days remain gaps. Aspect extraction is an experimental pretrained model; no independent domain ABSA accuracy has been established."
                ]
            if not summary.current.eligible:
                raise RuntimeError("no_eligible_current_data")
            if fail_stage == "report":
                raise RuntimeError("injected_report_failure")
            from analytics.monitoring import compare_summaries
            from pipeline.contracts import ReportSummary

            last = db.execute(
                "SELECT summary FROM snapshots WHERE brand=?", (settings.brand.casefold(),)
            ).fetchone()
            previous_summary = ReportSummary.model_validate_json(last[0]) if last else None
            summary.monitoring = compare_summaries(summary, previous_summary)
            html = render_summary(summary)
            publish = summary.status == "complete" or previous_summary is None
            if publish:
                db.execute(
                    "INSERT INTO snapshots VALUES(?,?,?,?) ON CONFLICT(brand) DO UPDATE SET run_id=excluded.run_id,summary=excluded.summary,html=excluded.html",
                    (settings.brand.casefold(), run_id, summary.model_dump_json(), html),
                )
            stage_durations["analytics_report"] = time.perf_counter() - stage_start
            metadata = {
                "counts": dict(counts),
                "source_status": source_status,
                "stage_seconds": stage_durations,
                "duration_seconds": time.perf_counter() - start,
                "report_mode": "deterministic",
                "source_permissions": permission_evidence,
                "device": settings.device,
                "model_checkpoint": backend.version,
                "db_bytes": settings.db_path.stat().st_size,
                "alerts": {"status": "skipped"},
                "artifacts": {
                    "summary_json": str(settings.output_dir / run_id / "summary.json"),
                    "html": str(settings.output_dir / run_id / "report.html"),
                    "authority": "sqlite:snapshots",
                },
                "snapshot_run_id": run_id if publish else previous_summary.run_id,
                "published": publish,
                "inference_by_source": [
                    dict(row)
                    for row in db.execute(
                        "SELECT m.source,COUNT(*) eligible,SUM(p.label IN ('POSITIVE','NEGATIVE','NEUTRAL')) scored,SUM(p.label='ABSTAIN') abstained,SUM(p.label='ERROR') failed,SUM(p.mention_id IS NULL) missing FROM mentions_v2 m LEFT JOIN predictions_v2 p ON p.mention_id=m.id AND p.model_version=? AND p.input_fingerprint=m.fingerprint WHERE m.brand=? AND m.timestamp<? AND m.synthetic=? GROUP BY m.source",
                        (version, settings.brand.casefold(), as_of, int(settings.mode == "demo")),
                    )
                ],
                "by_source": [
                    dict(row)
                    for row in db.execute(
                        "SELECT source,status,COUNT(*) count FROM ingestion_events WHERE run_id=? GROUP BY source,status",
                        (run_id,),
                    )
                ],
            }
            db.execute(
                "UPDATE runs SET status=?,ended_at=?,metadata=? WHERE id=?",
                (summary.status, now_utc(), json.dumps(metadata), run_id),
            )
        # DB snapshot is authoritative; export is derived and immutable by run ID.
        artifact_dir = settings.output_dir / run_id
        try:
            atomic_write(artifact_dir / "summary.json", summary.model_dump_json(indent=2) + "\n")
            atomic_write(artifact_dir / "report.html", html)
        except OSError:
            logger.warning(
                json.dumps(
                    {"run_id": run_id, "stage": "export", "error_category": "artifact_write_failed"}
                )
            )
        logger.info(
            json.dumps(
                {
                    "run_id": run_id,
                    "stage": "complete",
                    "status": summary.status,
                    "counts": dict(counts),
                    "duration_seconds": time.perf_counter() - start,
                }
            )
        )
        return summary
    except Exception as exc:
        # Exception details may contain source text or credentials. Persist only controlled categories.
        with database.transaction(settings.db_path) as db:
            db.execute(
                "UPDATE runs SET status='failed',ended_at=?,error_code='pipeline_stage_failed',metadata=? WHERE id=?",
                (
                    now_utc(),
                    json.dumps(
                        {
                            "counts": dict(counts),
                            "source_status": source_status,
                            "stage_seconds": stage_durations,
                        }
                    ),
                    run_id,
                ),
            )
        logger.error(
            json.dumps(
                {"run_id": run_id, "stage": "pipeline", "error_category": type(exc).__name__}
            )
        )
        raise
    finally:
        lock.release()
