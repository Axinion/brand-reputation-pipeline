import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from filelock import FileLock

import database
from api.main import create_app
from config import Settings
from nlp.sentiment_engine import DemoClassifier
from pipeline.runner import run


def settings(tmp_path):
    return Settings(db_path=tmp_path / "demo.db", output_dir=tmp_path / "reports")


def test_end_to_end_repeat_and_api(tmp_path):
    cfg = settings(tmp_path)
    first = run(cfg)
    second = run(cfg)
    assert first.current == second.current
    assert first.current.eligible == 12 and first.current.scored == 12
    assert first.current.counts == {"NEGATIVE": 4, "NEUTRAL": 4, "POSITIVE": 4}
    assert first.current.health_index == 50
    with database.connect(cfg.db_path, readonly=True) as db:
        assert db.execute("select count(*) from mentions_v2").fetchone()[0] == 12
        assert db.execute("select count(*) from predictions_v2").fetchone()[0] == 12
        m = json.loads(
            db.execute("select metadata from runs where id=?", (second.run_id,)).fetchone()[0]
        )
        assert m["counts"]["duplicate"] == 12 and m["counts"]["inference_eligible"] == 0
    with TestClient(create_app(cfg)) as client:
        assert client.get("/health/live").status_code == 200
        assert client.get("/health/ready").status_code == 200
        assert client.get("/v1/summary").json() == second.model_dump(mode="json")
        assert client.get("/v1/metrics").json()["eligible"] == 12
        assert client.post("/run").status_code == 404
        assert client.get("/v1/summary?brand=../etc").status_code == 422
        assert client.get("/v1/summary?brand=Other").status_code == 404
        assert client.get("/alerts?limit=1000").status_code == 422
        response = client.get("/report")
        assert "12" in response.text
        assert "default-src" in response.headers["content-security-policy"]
        with ThreadPoolExecutor(max_workers=4) as pool:
            assert all(
                s == 200
                for s in pool.map(lambda _: client.get("/v1/summary").status_code, range(12))
            )


@pytest.mark.parametrize("stage", ["store", "model", "report"])
def test_failure_preserves_snapshot(tmp_path, stage):
    cfg = settings(tmp_path)
    first = run(cfg)
    with pytest.raises(RuntimeError):
        run(cfg, fail_stage=stage)
    with database.connect(cfg.db_path, readonly=True) as db:
        assert (
            json.loads(db.execute("select summary from snapshots").fetchone()[0])["run_id"]
            == first.run_id
        )
        assert db.execute("select count(*) from runs where status='failed'").fetchone()[0] == 1
    with TestClient(create_app(cfg)) as client:
        assert client.get("/status").json()["last_run_status"] == "failed"


def test_lock_and_absent_stale(tmp_path):
    cfg = settings(tmp_path)
    with TestClient(create_app(cfg)) as client:
        assert client.get("/health/live").status_code == 200
        assert client.get("/health/ready").status_code == 503
        assert not cfg.db_path.exists()
    with FileLock(str(cfg.db_path) + ".writer.lock"):
        with pytest.raises(RuntimeError, match="writer_busy"):
            run(cfg)
    run(cfg)
    stale = cfg.model_copy(update={"freshness_hours": 1})
    with TestClient(create_app(stale)) as client:
        assert client.get("/health/ready").status_code == 503
        assert client.get("/status").json()["state"] == "stale"


def test_model_version_and_changed_text(tmp_path, mention):
    cfg = settings(tmp_path)
    run(cfg)

    class New(DemoClassifier):
        version = "new-demo-v2"

    run(cfg, classifier=New())
    with database.connect(cfg.db_path, readonly=True) as db:
        assert db.execute("select count(*) from predictions_v2").fetchone()[0] == 24
    with database.transaction(cfg.db_path) as db:
        database.store_mention(db, mention)
        database.store_mention(db, mention.model_copy(update={"text": "The service is bad!"}))
        assert (
            db.execute(
                "select count(*) from predictions_v2 where mention_id=?", (mention.id,)
            ).fetchone()[0]
            == 0
        )


def test_migration_disposable(tmp_path):
    import sqlite3

    disposable = tmp_path / "legacy.db"
    with sqlite3.connect(disposable) as fixture:
        fixture.executescript(
            (Path(__file__).resolve().parents[1] / "fixtures/legacy.sql").read_text()
        )
    result = database.migrate(disposable)
    assert (
        result["accepted"] == 2
        and result["rejected"] == 1
        and result["orphaned_legacy_predictions"] == 1
    )
    assert Path(str(disposable) + ".pre-v2.bak").exists()
    restored = tmp_path / "restored.db"
    database.backup(Path(str(disposable) + ".pre-v2.bak"), restored)
    with database.connect(restored, readonly=True) as original:
        assert original.execute("select count(*) from raw_mentions").fetchone()[0] == 3
    with pytest.raises(FileExistsError):
        database.backup(disposable, restored)

    with database.connect(disposable, readonly=True) as db:
        assert db.execute("pragma integrity_check").fetchone()[0] == "ok"
        assert db.execute("pragma foreign_key_check").fetchall() == []
        assert db.execute("select count(*) from raw_mentions").fetchone()[0] == 3
        assert db.execute("select count(*) from snapshots").fetchone()[0] == 0
        assert db.execute("select count(*) from predictions_v2").fetchone()[0] == 0


def test_calendar_boundaries_and_rejections(tmp_path):
    from pipeline.contracts import Mention
    from reports.report_generator import build_summary

    cfg = settings(tmp_path)
    first = run(cfg)
    with database.transaction(cfg.db_path) as db:
        for i, t in enumerate(
            ["2026-11-19T00:00:00Z", "2026-11-26T00:00:00Z", "2026-12-03T00:00:00Z"]
        ):
            m = Mention(
                brand="Netflix",
                source="fixture",
                source_detail="boundaries",
                native_id=str(i),
                text="A good service for a family!",
                timestamp=t,
                provenance="authored",
                synthetic=True,
            )
            database.store_mention(db, m)
        s = build_summary(
            db,
            cfg,
            first.run_id,
            first.model_version,
            "2026-12-03T00:00:00Z",
            {"fixture": {"status": "complete"}},
        )
        assert s.current.eligible == 13 and s.previous.eligible == 1
        assert s.current.missing == 1 and s.status == "degraded"
        with pytest.raises(ValueError):
            build_summary(db, cfg, first.run_id, first.model_version, "2026-12-03T01:00:00Z", {})


def test_restart_recovery_and_corrupt_snapshot(tmp_path):
    cfg = settings(tmp_path)
    run(cfg)
    with database.transaction(cfg.db_path) as db:
        db.execute("update runs set status='running'")
    run(cfg)
    with database.transaction(cfg.db_path) as db:
        assert (
            db.execute(
                "select count(*) from runs where error_code='interrupted_writer'"
            ).fetchone()[0]
            == 1
        )
        good_payload = db.execute("select summary from snapshots").fetchone()[0]
        db.execute("update snapshots set summary='invalid-json'")
    with TestClient(create_app(cfg)) as client:
        assert client.get("/health/ready").status_code == 503
        assert client.get("/health/live").status_code == 200
    invalid_time = json.loads(good_payload)
    invalid_time["freshness"] = {"fixture": "invalid-timestamp"}
    with database.transaction(cfg.db_path) as db:
        db.execute("UPDATE snapshots SET summary=?", (json.dumps(invalid_time),))
    with TestClient(create_app(cfg)) as client:
        assert client.get("/health/ready").status_code == 503
        assert client.get("/v1/summary").status_code == 503


@pytest.fixture(autouse=True)
def fixed_api_clock(monkeypatch):
    from datetime import datetime, timezone

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return cls(2026, 12, 4, tzinfo=timezone.utc)

    monkeypatch.setattr("api.main.datetime", Clock)


def test_degraded_run_keeps_last_good_and_batches(tmp_path, monkeypatch):
    cfg = settings(tmp_path)

    class SometimesBroken(DemoClassifier):
        def predict(self, items):
            result = super().predict(items)
            if items[0]["id"].startswith("0"):
                return []
            return result

    run(cfg)
    # Explicit partial inference failure must not replace a complete snapshot.
    original = database.connect(cfg.db_path, readonly=True)
    old = original.execute("select run_id from snapshots").fetchone()[0]
    original.close()

    class Partial(DemoClassifier):
        def predict(self, items):
            result = super().predict(items)
            result[0]["probabilities"] = {"POSITIVE": 2}
            return result

    result = run(cfg, classifier=Partial(), rebuild=True)
    assert result.status == "degraded"
    with database.connect(cfg.db_path, readonly=True) as db:
        assert db.execute("select run_id from snapshots").fetchone()[0] == old


def test_aspect_version_replacement(tmp_path):
    cfg = settings(tmp_path)

    class Extractor:
        version = "test-extractor-v1"

        def __call__(self, texts):
            return [
                {
                    "aspect": ["price", "cost"],
                    "sentiment": ["NEGATIVE", "NEGATIVE"],
                    "confidence": [0.9, 0.8],
                }
                for _ in texts
            ]

    a = run(cfg, extractor=Extractor())
    assert a.current.eligible == 12 and a.aspects["price"]["count"] == 12
    assert a.aspects["price"]["score"] == -1

    class Updated(Extractor):
        version = "test-extractor-v2"

        def __call__(self, texts):
            return [
                {"aspect": ["quality"], "sentiment": ["POSITIVE"], "confidence": [0.9]}
                for _ in texts
            ]

    b = run(cfg, extractor=Updated())
    assert "price" not in b.aspects and b.aspects["quality"]["count"] == 12


def test_model_initialization_failure_is_durable(tmp_path, monkeypatch):
    cfg = Settings(mode="live", db_path=tmp_path / "live.db", output_dir=tmp_path / "out")

    def unavailable(*args, **kwargs):
        raise RuntimeError("test download unavailable")

    monkeypatch.setattr("pipeline.runner.get_classifier", unavailable)
    monkeypatch.setattr("pipeline.runner.enforce_live_permissions", lambda *_: [])
    with pytest.raises(RuntimeError):
        run(cfg)
    with database.connect(cfg.db_path, readonly=True) as db:
        assert db.execute("select status from runs").fetchone()[0] == "failed"
        assert db.execute("select count(*) from snapshots").fetchone()[0] == 0


def test_aggregate_only_publication(tmp_path):
    from pipeline.publication import snapshot

    cfg = settings(tmp_path)
    summary = run(cfg)
    src = tmp_path / "summary.json"
    src.write_text(summary.model_dump_json())
    dest = tmp_path / "public.db"
    snapshot(src, dest)
    with database.connect(dest, readonly=True) as db:
        assert db.execute("select count(*) from mentions_v2").fetchone()[0] == 0
        assert db.execute("select count(*) from predictions_v2").fetchone()[0] == 0
    with TestClient(create_app(cfg.model_copy(update={"db_path": dest}))) as client:
        assert client.get("/v1/summary").json()["current"]["eligible"] == 12
    with pytest.raises(FileExistsError):
        snapshot(src, dest)
    bad = summary.model_dump()
    bad["current"]["scored"] = 99
    src.write_text(json.dumps(bad))
    with pytest.raises(ValueError):
        snapshot(src, tmp_path / "invalid.db")
    assert not (tmp_path / "invalid.db").exists()


def test_repeated_aspect_terms_preserve_polarity_and_offsets(tmp_path):
    from pipeline.contracts import stable_id

    cfg = settings(tmp_path)

    class Spans:
        version = "span-fixture-v1"

        def __call__(self, texts):
            results = []
            for text in texts:
                # Identical term text at distinct offsets must retain opposing polarities.
                first, second = next(
                    (i, j)
                    for i, c in enumerate(text)
                    for j, d in enumerate(text)
                    if i < j and c == d and c.isalpha()
                )
                other = next(
                    i for i, c in enumerate(text) if i not in {first, second} and c.isalpha()
                )
                spans = [
                    dict(
                        start=first,
                        end=first + 1,
                        term=text[first : first + 1],
                        label="NEGATIVE",
                        category="price",
                        confidence=0.9,
                    ),
                    dict(
                        start=second,
                        end=second + 1,
                        term=text[second : second + 1],
                        label="POSITIVE",
                        category="price",
                        confidence=0.8,
                    ),
                    dict(
                        start=other,
                        end=other + 1,
                        term=text[other : other + 1],
                        label="UNKNOWN",
                        category="price",
                        confidence=0.6,
                        reason="model_unknown_polarity",
                    ),
                ]
                results.append(
                    dict(format="spans-v1", spans=spans, truncated=False, output_id=stable_id(text))
                )
            return results

    first = run(cfg, extractor=Spans())
    second = run(cfg, extractor=Spans())
    assert first.aspects["price"] == {"count": 12, "score": 0}
    assert second.aspect_status["mentions_processed"] == 12
    with database.connect(cfg.db_path, readonly=True) as db:
        assert db.execute("select count(*) from aspect_spans").fetchone()[0] == 36
        assert second.aspect_status["span_counts"]["UNKNOWN"] == 12
        assert (
            db.execute(
                "SELECT COUNT(*) FROM (SELECT mention_id,term FROM aspect_spans GROUP BY mention_id,term HAVING COUNT(*)=2)"
            ).fetchone()[0]
            == 12
        )
        assert db.execute("pragma foreign_key_check").fetchall() == []
