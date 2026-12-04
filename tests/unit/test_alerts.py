from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

import database
from analytics.alert_engine import alert_key, deliver, format_email, format_slack_message


def test_channel_claim_retry_and_escape(tmp_path):
    path = tmp_path / "alerts.db"
    database.init_db(path)
    alert = {
        "brand": "Netflix",
        "date": "2026-12-01",
        "aspect": "overall",
        "type": "sentiment_drop",
    }
    calls = []

    def successful(message):
        calls.append(message)
        return True

    assert deliver(path, alert, "slack", successful) == "skipped"
    assert not calls
    assert deliver(path, alert, "slack", successful, dry_run=False) == "sent"
    assert deliver(path, alert, "email", lambda _: False, dry_run=False) == "failed"
    assert deliver(path, alert, "slack", successful, dry_run=False) == "sent"
    assert len(calls) == 1
    with database.transaction(path) as db:
        db.execute(
            "UPDATE deliveries SET updated_at=? WHERE channel='email'",
            ((datetime.now(timezone.utc) - timedelta(minutes=10)).isoformat(),),
        )
    assert deliver(path, alert, "email", successful, dry_run=False) == "sent"
    assert len(calls) == 2
    assert "<script>" not in format_email(alert, ["<script>alert(1)</script>"])
    assert format_slack_message(alert, ["<@everyone>"])["blocks"][0]["text"]["type"] == "plain_text"
    assert alert_key(alert) == alert_key(alert | {"brand": "NETFLIX"})


def test_concurrent_delivery_claim(tmp_path):
    path = tmp_path / "alerts.db"
    database.init_db(path)
    alert = {"brand": "N", "date": "2026-12-01", "aspect": "overall", "type": "volume_spike"}
    calls = []

    def send(_):
        calls.append(1)
        return True

    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(lambda _: deliver(path, alert, "slack", send, dry_run=False), range(8)))
    assert len(calls) == 1
