"""Versioned SQLite storage. Legacy tables are preserved, never served implicitly."""

import json
import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path
from urllib.parse import quote

from pipeline.contracts import Mention, now_utc

SCHEMA = """
CREATE TABLE IF NOT EXISTS schema_versions(version INTEGER PRIMARY KEY, applied_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS runs(
 id TEXT PRIMARY KEY, brand TEXT NOT NULL, started_at TEXT NOT NULL, ended_at TEXT,
 status TEXT NOT NULL CHECK(status IN ('running','complete','degraded','failed')),
 mode TEXT NOT NULL, model_version TEXT NOT NULL, config_hash TEXT NOT NULL, code_version TEXT NOT NULL,
 metadata TEXT NOT NULL DEFAULT '{}', error_code TEXT);
CREATE TABLE IF NOT EXISTS mentions_v2(
 id TEXT PRIMARY KEY, brand TEXT NOT NULL, source TEXT NOT NULL, source_detail TEXT NOT NULL,
 native_id TEXT NOT NULL, timestamp TEXT NOT NULL, ingested_at TEXT NOT NULL,
 text TEXT NOT NULL, normalized_text TEXT NOT NULL, fingerprint TEXT NOT NULL,
 rating INTEGER CHECK(rating BETWEEN 1 AND 5), engagement_score REAL, language TEXT NOT NULL CHECK(language='en'),
 provenance TEXT NOT NULL, synthetic INTEGER NOT NULL CHECK(synthetic IN (0,1)),
 normalization_version TEXT NOT NULL, url TEXT NOT NULL,
 UNIQUE(brand,source,source_detail,native_id),
 CHECK(rating IS NULL OR (source='app_review' AND source_detail IN ('google_play','app_store'))));
CREATE INDEX IF NOT EXISTS mentions_brand_date ON mentions_v2(brand,timestamp);
CREATE INDEX IF NOT EXISTS mentions_fingerprint ON mentions_v2(fingerprint);
CREATE TABLE IF NOT EXISTS predictions_v2(
 mention_id TEXT NOT NULL REFERENCES mentions_v2(id), model_version TEXT NOT NULL,
 input_fingerprint TEXT NOT NULL, label TEXT NOT NULL CHECK(label IN ('NEGATIVE','NEUTRAL','POSITIVE','ABSTAIN','ERROR')),
 payload TEXT NOT NULL, run_id TEXT NOT NULL REFERENCES runs(id),
 PRIMARY KEY(mention_id,model_version));
CREATE TABLE IF NOT EXISTS aspects_v2(
 mention_id TEXT NOT NULL REFERENCES mentions_v2(id), model_version TEXT NOT NULL,
 term TEXT NOT NULL, category TEXT NOT NULL, label TEXT NOT NULL CHECK(label IN ('NEGATIVE','NEUTRAL','POSITIVE')),
 confidence REAL NOT NULL CHECK(confidence BETWEEN 0 AND 1),
 PRIMARY KEY(mention_id,model_version,term,category));
CREATE TABLE IF NOT EXISTS aspect_inference(
 mention_id TEXT NOT NULL REFERENCES mentions_v2(id), model_version TEXT NOT NULL,
 status TEXT NOT NULL CHECK(status IN ('scored','empty')), payload TEXT NOT NULL,
 run_id TEXT NOT NULL REFERENCES runs(id), PRIMARY KEY(mention_id,model_version));
CREATE TABLE IF NOT EXISTS aspect_spans(
 mention_id TEXT NOT NULL, model_version TEXT NOT NULL, start INTEGER NOT NULL CHECK(start>=0),
 end INTEGER NOT NULL CHECK(end>start), term TEXT NOT NULL, category TEXT NOT NULL,
 label TEXT NOT NULL CHECK(label IN ('NEGATIVE','NEUTRAL','POSITIVE','UNKNOWN','ABSTAIN')),
 confidence REAL NOT NULL CHECK(confidence BETWEEN 0 AND 1), payload TEXT NOT NULL,
 PRIMARY KEY(mention_id,model_version,start,end),
 FOREIGN KEY(mention_id,model_version) REFERENCES aspect_inference(mention_id,model_version) ON DELETE CASCADE);
CREATE TABLE IF NOT EXISTS ingestion_events(
 run_id TEXT NOT NULL REFERENCES runs(id), ordinal INTEGER NOT NULL, source TEXT NOT NULL,
 status TEXT NOT NULL CHECK(status IN ('accepted','duplicate','rejected')), reason TEXT, reference TEXT,
 PRIMARY KEY(run_id,ordinal));
CREATE TABLE IF NOT EXISTS legacy_id_map(legacy_id TEXT PRIMARY KEY, mention_id TEXT REFERENCES mentions_v2(id));
CREATE TABLE IF NOT EXISTS snapshots(
 brand TEXT PRIMARY KEY, run_id TEXT NOT NULL REFERENCES runs(id), summary TEXT NOT NULL, html TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS deliveries(
 alert_key TEXT NOT NULL, channel TEXT NOT NULL, status TEXT NOT NULL CHECK(status IN ('pending','sent','failed','skipped')),
 attempts INTEGER NOT NULL DEFAULT 0, updated_at TEXT NOT NULL, error_code TEXT,
 PRIMARY KEY(alert_key,channel));
"""


def connect(path, readonly=False):
    path = Path(path).resolve()
    if readonly:
        db = sqlite3.connect(f"file:{quote(str(path))}?mode=ro", uri=True, timeout=5)
        db.execute("PRAGMA query_only=ON")
    else:
        path.parent.mkdir(parents=True, exist_ok=True)
        db = sqlite3.connect(path, timeout=5)
        db.execute("PRAGMA journal_mode=WAL")
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    db.execute("PRAGMA busy_timeout=5000")
    return db


@contextmanager
def transaction(path):
    with closing(connect(path)) as db:
        with db:
            db.execute("BEGIN IMMEDIATE")
            yield db


def backup(source, destination):
    target = Path(destination)
    if target.exists():
        raise FileExistsError("backup destination exists")
    target.parent.mkdir(parents=True, exist_ok=True)
    with closing(connect(source, readonly=True)) as src, closing(sqlite3.connect(target)) as dst:
        src.backup(dst)


def init_db(path):
    with closing(connect(path)) as db:
        db.executescript(SCHEMA)
        with db:
            db.execute("INSERT OR IGNORE INTO schema_versions VALUES(2,?)", (now_utc(),))


def store_mention(db, mention: Mention):
    values = mention.model_dump()
    values.update(
        id=mention.id,
        brand=mention.brand.casefold(),
        normalized_text=mention.normalized_text,
        fingerprint=mention.fingerprint,
    )
    old = db.execute("SELECT fingerprint FROM mentions_v2 WHERE id=?", (mention.id,)).fetchone()
    columns = list(values)
    db.execute(
        f"INSERT INTO mentions_v2 ({','.join(columns)}) VALUES ({','.join('?' for _ in columns)}) ON CONFLICT(id) DO UPDATE SET "
        + ",".join(f"{k}=excluded.{k}" for k in columns if k not in {"id", "ingested_at"}),
        list(values.values()),
    )
    if old and old[0] != mention.fingerprint:
        db.execute("DELETE FROM predictions_v2 WHERE mention_id=?", (mention.id,))
        db.execute("DELETE FROM aspects_v2 WHERE mention_id=?", (mention.id,))
        db.execute("DELETE FROM aspect_inference WHERE mention_id=?", (mention.id,))
    return "duplicate" if old and old[0] == mention.fingerprint else "accepted"


def store_predictions(db, predictions, fingerprints, run_id, aspects=()):
    for p in predictions:
        db.execute(
            "INSERT INTO predictions_v2 VALUES(?,?,?,?,?,?) ON CONFLICT(mention_id,model_version) DO UPDATE SET input_fingerprint=excluded.input_fingerprint,label=excluded.label,payload=excluded.payload,run_id=excluded.run_id",
            (
                p.mention_id,
                p.model_version,
                fingerprints[p.mention_id],
                p.label,
                p.model_dump_json(),
                run_id,
            ),
        )
        db.execute(
            "DELETE FROM aspects_v2 WHERE mention_id=? AND model_version=?",
            (p.mention_id, p.model_version),
        )
        db.execute(
            "DELETE FROM aspect_inference WHERE mention_id=? AND model_version=?",
            (p.mention_id, p.model_version),
        )
    for a in aspects:
        if isinstance(a, dict):
            db.execute(
                "INSERT INTO aspect_inference VALUES(?,?,?,?,?)",
                (
                    a["mention_id"],
                    a["model_version"],
                    "scored" if a["spans"] else "empty",
                    json.dumps(a, allow_nan=False),
                    run_id,
                ),
            )
            for span in a["spans"]:
                db.execute(
                    "INSERT INTO aspect_spans VALUES(?,?,?,?,?,?,?,?,?)",
                    (
                        a["mention_id"],
                        a["model_version"],
                        span["start"],
                        span["end"],
                        span["term"],
                        span["category"],
                        span["label"],
                        span["confidence"],
                        json.dumps(span, allow_nan=False),
                    ),
                )
        else:
            db.execute("INSERT INTO aspects_v2 VALUES(?,?,?,?,?,?)", a)


def migrate(path):
    """Back up first; migrate trusted structure but quarantine uncertain provenance/labels."""
    destination = Path(str(path) + ".pre-v2.bak")
    backup(path, destination)
    init_db(path)
    counts = {"accepted": 0, "rejected": 0, "duplicate": 0, "orphaned_legacy_predictions": 0}
    from pydantic import ValidationError

    from pipeline.contracts import stable_id

    with transaction(path) as db:
        run = stable_id("migration", now_utc())
        db.execute(
            "INSERT INTO runs(id,brand,started_at,status,mode,model_version,config_hash,code_version) VALUES(?,?,?,'running','live','legacy-unverified','migration','migration')",
            (run, "legacy", now_utc()),
        )
        tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if "raw_mentions" in tables:
            for i, row in enumerate(db.execute("SELECT * FROM raw_mentions").fetchall()):
                r = dict(row)
                try:
                    m = Mention(
                        brand=r["brand"],
                        source=r["source"],
                        source_detail=r["source_detail"] or r["source"],
                        native_id=r["id"],
                        text=r["text"],
                        timestamp=r["timestamp"],
                        ingested_at=r["created_at"],
                        url=r["url"] or "",
                        rating=r["score"] if r["source"] == "app_review" else None,
                        engagement_score=r["score"] if r["source"] == "reddit" else None,
                        provenance="legacy: native ID unavailable; redistribution unverified",
                        synthetic=str(r["id"]).startswith("mock_"),
                    )
                    status = store_mention(db, m)
                    db.execute("INSERT OR REPLACE INTO legacy_id_map VALUES(?,?)", (r["id"], m.id))
                    reason = None
                except (ValidationError, ValueError, TypeError):
                    status = "rejected"
                    reason = "invalid_legacy_contract"
                counts[status] += 1
                db.execute(
                    "INSERT INTO ingestion_events VALUES(?,?,?,?,?,?)",
                    (run, i, r.get("source", "unknown"), status, reason, stable_id(r.get("id"))),
                )
            if "scored_mentions" in tables:
                counts["orphaned_legacy_predictions"] = db.execute(
                    "SELECT COUNT(*) FROM scored_mentions s LEFT JOIN raw_mentions r ON s.mention_id=r.id WHERE r.id IS NULL"
                ).fetchone()[0]
        db.execute(
            "UPDATE runs SET status='degraded',ended_at=?,metadata=? WHERE id=?",
            (now_utc(), json.dumps(counts), run),
        )
    return {"backup": str(destination), **counts}
