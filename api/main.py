"""Read-only serving: no inference imports, client paths, subprocesses or raw text."""

import json
import logging
import sqlite3
import time
from contextlib import closing
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

import database
from config import Settings
from pipeline.contracts import ReportSummary, utc

logger = logging.getLogger("brand_api")


class Health(BaseModel):
    status: str
    version: str = "0.2.0rc1"


class Status(BaseModel):
    brand: str
    snapshot_run_id: str
    last_run_id: str | None
    last_run_status: str | None
    state: str
    data_freshness: dict[str, str | None]
    mode: str


class Alerts(BaseModel):
    brand: str
    alerts: list[dict]
    status: str = "complete"
    reason: str = "Exploratory prior-only trend rules; no labeled event evaluation"


class Metrics(BaseModel):
    snapshot_run_id: str
    coverage: float | None
    eligible: int
    failed: int
    abstained: int
    state: str
    source_status: dict[str, dict]
    monitoring: dict


def create_app(settings=None):
    settings = settings or Settings.from_env()
    app = FastAPI(title="Brand Reputation Read-only API", version="0.2.0rc1")

    def snapshot(brand=None):
        name = brand or settings.brand
        if name.casefold() != settings.brand.casefold():
            raise HTTPException(404, "Brand not available")
        try:
            with closing(database.connect(settings.db_path, readonly=True)) as db:
                version = db.execute("SELECT MAX(version) FROM schema_versions").fetchone()[0]
                if version != 2:
                    raise ValueError("schema")
                row = db.execute(
                    "SELECT summary,html FROM snapshots WHERE brand=?", (name.casefold(),)
                ).fetchone()
                if not row:
                    raise HTTPException(503, "Validated snapshot unavailable")
                summary = ReportSummary.model_validate_json(row["summary"])
                return summary, row["html"]
        except (sqlite3.Error, ValueError, OSError):
            raise HTTPException(503, "Validated snapshot unavailable") from None

    def state(s):
        now = datetime.now(timezone.utc)
        try:
            times = [datetime.fromisoformat(utc(x)) for x in s.freshness.values() if x]
        except (TypeError, ValueError):
            return "invalid"
        if any(t > now + timedelta(minutes=5) for t in times):
            return "invalid"
        if not times or any(now - t > timedelta(hours=settings.freshness_hours) for t in times):
            return "stale"
        return s.status

    @app.middleware("http")
    async def request_metadata(request: Request, call_next):
        start = time.perf_counter()
        request_id = str(uuid4())
        response = await call_next(request)
        latency = (time.perf_counter() - start) * 1000
        response.headers["X-Request-ID"] = request_id
        response.headers["Server-Timing"] = f"app;dur={latency:.3f}"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Content-Security-Policy"] = (
            "default-src 'none'; style-src 'unsafe-inline'; img-src data:; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"
        )
        response.headers["Referrer-Policy"] = "no-referrer"
        logger.info(
            json.dumps(
                {
                    "request_id": request_id,
                    "route": getattr(request.scope.get("route"), "path", "<unmatched>"),
                    "status": response.status_code,
                    "latency_ms": latency,
                }
            )
        )
        return response

    @app.get("/health/live", response_model=Health)
    @app.get("/health", response_model=Health)
    def live():
        return Health(status="alive")

    @app.get("/health/ready", response_model=Health)
    def ready():
        s, _ = snapshot()
        if state(s) != "complete":
            raise HTTPException(503, "Snapshot stale or degraded")
        return Health(status="ready")

    @app.get("/v1/summary", response_model=ReportSummary)
    @app.get("/health-score", response_model=ReportSummary)
    def summary(
        brand: str | None = Query(
            default=None, min_length=1, max_length=64, pattern=r"^[A-Za-z0-9][A-Za-z0-9 _-]*$"
        ),
    ):
        s, _ = snapshot(brand)
        if state(s) != "complete":
            raise HTTPException(503, "Snapshot stale or degraded; dated report remains available")
        return s

    @app.get("/status", response_model=Status)
    @app.get("/v1/status", response_model=Status)
    def status():
        s, _ = snapshot()
        with closing(database.connect(settings.db_path, readonly=True)) as db:
            last = db.execute(
                "SELECT id,status FROM runs WHERE brand=? ORDER BY started_at DESC LIMIT 1",
                (settings.brand.casefold(),),
            ).fetchone()
        return Status(
            brand=s.brand,
            snapshot_run_id=s.run_id,
            last_run_id=last["id"] if last else None,
            last_run_status=last["status"] if last else None,
            state=state(s),
            data_freshness=s.freshness,
            mode=s.mode,
        )

    @app.get("/v1/metrics", response_model=Metrics)
    def metrics():
        s, _ = snapshot()
        return {
            "snapshot_run_id": s.run_id,
            "coverage": s.current.coverage,
            "eligible": s.current.eligible,
            "failed": s.current.failed,
            "abstained": s.current.abstained,
            "state": state(s),
            "source_status": s.source_status,
            "monitoring": s.monitoring,
        }

    @app.get("/alerts", response_model=Alerts)
    def alerts(limit: int = Query(20, ge=1, le=100)):
        s, _ = snapshot()
        return Alerts(brand=s.brand, alerts=s.alerts[:limit])

    @app.get("/report", response_class=HTMLResponse)
    @app.get("/", response_class=HTMLResponse)
    def report():
        return HTMLResponse(snapshot()[1])

    # No mutation routes are registered. POST /run returns 404.
    return app


app = create_app()
