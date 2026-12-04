"""Channel-specific transactional claims. No external transport enabled by default."""

import html
import json
from datetime import datetime, timedelta, timezone

from database import transaction
from pipeline.contracts import now_utc, stable_id


def alert_key(alert):
    return stable_id(alert["brand"].casefold(), alert["date"], alert["aspect"], alert["type"])


def format_email(alert, top_mentions, health_score_info=None):
    return (
        "<h2>"
        + html.escape(f"{alert['brand']} {alert.get('type', 'alert')}")
        + "</h2><ul>"
        + "".join("<li>" + html.escape(m) + "</li>" for m in top_mentions)
        + "</ul>"
    )


def format_slack_message(alert, top_mentions, health_score_info=None):
    return {
        "blocks": [
            {
                "type": "section",
                "text": {
                    "type": "plain_text",
                    "text": f"{alert['brand']} {alert.get('type', 'alert')}\n"
                    + "\n".join(top_mentions),
                },
            }
        ]
    }


def deliver(path, alert, channel, transport=None, dry_run=True, max_attempts=3):
    key = alert_key(alert)
    with transaction(path) as db:
        row = db.execute(
            "SELECT * FROM deliveries WHERE alert_key=? AND channel=?", (key, channel)
        ).fetchone()
        if row and row["status"] == "sent":
            return "sent"
        if dry_run or transport is None:
            if row is None:
                db.execute(
                    "INSERT INTO deliveries VALUES(?,?,'skipped',0,?,NULL)",
                    (key, channel, now_utc()),
                )
            return "skipped"
        if row:
            age = datetime.now(timezone.utc) - datetime.fromisoformat(row["updated_at"])
            if (
                row["attempts"] >= max_attempts
                or row["status"] == "pending"
                and age < timedelta(minutes=5)
                or row["status"] == "failed"
                and age < timedelta(seconds=2 ** row["attempts"])
            ):
                return row["status"]
        db.execute(
            "INSERT INTO deliveries VALUES(?,?,'pending',1,?,NULL) ON CONFLICT(alert_key,channel) DO UPDATE SET status='pending',attempts=attempts+1,updated_at=excluded.updated_at,error_code=NULL",
            (key, channel, now_utc()),
        )
    try:
        ok = (
            transport(json.dumps({k: alert[k] for k in ("brand", "date", "aspect", "type")}))
            is True
        )
    except Exception:
        ok = False
    status = "sent" if ok else "failed"
    with transaction(path) as db:
        db.execute(
            "UPDATE deliveries SET status=?,updated_at=?,error_code=? WHERE alert_key=? AND channel=?",
            (status, now_utc(), None if ok else "delivery_failed", key, channel),
        )
    return status


def run_alert_engine(*args, **kwargs):
    return {
        "status": "skipped",
        "reason": "external delivery requires an explicitly authorized transport",
    }
