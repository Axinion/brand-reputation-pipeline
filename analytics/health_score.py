"""Heuristic proxy, not a validated business KPI. Support and gaps remain explicit."""

ASPECT_WEIGHTS = {"quality": 0.30, "ux": 0.25, "price": 0.20, "support": 0.15, "delivery": 0.10}


def composite(aspects, minimum_support=3):
    supported = {
        a: r
        for a, r in aspects.items()
        if a in ASPECT_WEIGHTS and r["count"] >= minimum_support and r["score"] is not None
    }
    if not supported:
        return None
    if any(not -1 <= r["score"] <= 1 for r in supported.values()):
        raise ValueError("score outside [-1,1]")
    return 50 * (
        1
        + sum(ASPECT_WEIGHTS[a] * r["score"] for a, r in supported.items())
        / sum(ASPECT_WEIGHTS[a] for a in supported)
    )


def smooth_calendar(rows, window_days=7, minimum_days=3):
    from datetime import date, timedelta

    output = []
    for row in sorted(rows, key=lambda r: r["date"]):
        end = date.fromisoformat(row["date"])
        start = end - timedelta(days=window_days - 1)
        prior = [
            r["score"]
            for r in rows
            if start <= date.fromisoformat(r["date"]) <= end and r["score"] is not None
        ]
        output.append(
            row
            | {"smoothed_score": sum(prior) / len(prior) if len(prior) >= minimum_days else None}
        )
    return output
