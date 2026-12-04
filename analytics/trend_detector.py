"""Prior-only calendar baselines. Exploratory alerts, no multiple-testing guarantee."""

import statistics
from datetime import date, timedelta


def detect_trends(rows, window_days=7, minimum_days=3, minimum_support=3):
    alerts = []
    for row in sorted(rows, key=lambda r: r["date"]):
        day = date.fromisoformat(row["date"])
        prior = [
            r
            for r in rows
            if day - timedelta(days=window_days) <= date.fromisoformat(r["date"]) < day
            and r["aspect"] == row["aspect"]
            and r["count"] >= minimum_support
            and r["score"] is not None
        ]
        if len(prior) < minimum_days or row["count"] < minimum_support or row["score"] is None:
            continue
        mean = statistics.mean(r["score"] for r in prior)
        std = statistics.stdev(r["score"] for r in prior)
        count_mean = statistics.mean(r["count"] for r in prior)
        z = (row["score"] - mean) / std if std > 0 else None
        kind = (
            "sentiment_drop"
            if z is not None and z <= -1.5
            else "sentiment_rise"
            if z is not None and z >= 1.5
            else None
        )
        if kind:
            alerts.append(
                row
                | {
                    "type": kind,
                    "baseline_mean": mean,
                    "baseline_std": std,
                    "z_score": z,
                    "severity": "high" if abs(z) >= 2.5 else "medium",
                }
            )
        if row["count"] >= 2 * count_mean:
            alerts.append(
                row
                | {
                    "type": "volume_spike",
                    "baseline_mean": mean,
                    "baseline_std": std,
                    "z_score": z,
                    "severity": "medium",
                }
            )
    return alerts
