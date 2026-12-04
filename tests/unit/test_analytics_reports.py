import pytest

from analytics.aggregator import aggregate_period
from analytics.health_score import composite, smooth_calendar
from analytics.trend_detector import detect_trends
from pipeline.contracts import ReportSummary
from reports.render_template import render_summary
from reports.report_generator import grounded_narrative


def test_weighting():
    rows = [{"source": "fixture", "label": "POSITIVE"}] * 9 + [
        {"source": "fixture", "label": "NEGATIVE"}
    ]
    m = aggregate_period(rows)
    assert m.positive_rate == 0.9 and m.sentiment == 0.8 and m.health_index == 90
    assert aggregate_period([]).health_index is None
    assert aggregate_period(rows[:1]).health_index is None
    assert composite({"quality": {"count": 3, "score": 1}}) == 100
    assert composite({}) is None


def test_prior_baseline():
    rows = [
        {"date": f"2026-12-0{i}", "aspect": "overall", "score": s, "count": 5}
        for i, s in enumerate([0, 0.1, -0.1, -1], 1)
    ]
    alerts = detect_trends(rows)
    assert alerts[0]["baseline_mean"] == pytest.approx(0)
    assert alerts[0]["type"] == "sentiment_drop"
    assert detect_trends([r | {"score": 0} for r in rows]) == []
    assert (
        smooth_calendar([{"date": "2026-01-01", "score": 50}, {"date": "2026-12-01", "score": 90}])[
            -1
        ]["smoothed_score"]
        is None
    )


def test_safe_report():
    s = ReportSummary(
        brand="<script>alert(1)</script>",
        run_id="x",
        status="degraded",
        mode="demo",
        as_of="2026-12-03",
        generated_at="2026-12-03",
        period_start="2026-11-26",
        previous_start="2026-11-19",
        model_version="stub",
        current=aggregate_period([]),
        previous=aggregate_period([]),
    )
    h = render_summary(s, narrative="<img src=x onerror=alert(1)> [x](javascript:alert(1))")
    assert "<script>" not in h and "<img src=x" not in h
    assert "Unavailable" in h
    assert grounded_narrative(s, lambda _: {"made_up": 999})[1:] == (
        "deterministic",
        "provider_output_invalid",
    )
