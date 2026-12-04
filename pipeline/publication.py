"""Build a new aggregate-only serving DB from a validated summary; never include raw content."""

import json
from datetime import datetime
from pathlib import Path

import database
from pipeline.contracts import ReportSummary, stable_id, utc
from reports.render_template import render_summary


def snapshot(summary_path, destination, approved_live=False):
    destination = Path(destination)
    if destination.exists():
        raise FileExistsError("destination exists; choose a new snapshot path")
    summary = ReportSummary.model_validate_json(Path(summary_path).read_text())
    if summary.mode == "live" and not approved_live:
        raise ValueError("live publication requires explicit owner rights approval")
    if (
        summary.status != "complete"
        or summary.current.failed
        or summary.current.missing
        or not summary.current.eligible
        or any(s.get("status") != "complete" for s in summary.source_status.values())
    ):
        raise ValueError("only complete summaries may be published")
    if len(summary.evidence_ids) != summary.current.eligible or any(
        len(value) != 64 or any(c not in "0123456789abcdef" for c in value)
        for value in summary.evidence_ids
    ):
        raise ValueError("hashed evidence references required")
    start = datetime.fromisoformat(utc(summary.period_start))
    end = datetime.fromisoformat(utc(summary.as_of))
    if (end - start).days != 7:
        raise ValueError("invalid report interval")
    html = render_summary(summary)
    database.init_db(destination)
    try:
        with database.transaction(destination) as db:
            db.execute(
                "INSERT INTO runs VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                (
                    summary.run_id,
                    summary.brand.casefold(),
                    summary.generated_at,
                    summary.generated_at,
                    summary.status,
                    summary.mode,
                    summary.model_version,
                    stable_id(summary.model_dump(mode="json")),
                    "aggregate-snapshot-v2",
                    json.dumps(
                        {
                            "publication": "aggregate-only",
                            "source_summary_hash": stable_id(Path(summary_path).read_text()),
                        }
                    ),
                    None,
                ),
            )
            db.execute(
                "INSERT INTO snapshots VALUES(?,?,?,?)",
                (summary.brand.casefold(), summary.run_id, summary.model_dump_json(), html),
            )
    except Exception:
        # An unsuccessful new destination is retained for diagnosis; no existing data is deleted.
        raise
    return {
        "run_id": summary.run_id,
        "mode": summary.mode,
        "raw_rows": 0,
        "destination": str(destination),
    }
