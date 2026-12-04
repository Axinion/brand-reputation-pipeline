"""Overall grain: one eligible mention, one declared model version, UTC interval."""

from collections import Counter

from pipeline.contracts import LABELS, PeriodMetrics


def aggregate_period(rows, minimum_support=3):
    counts = Counter(r.get("label") for r in rows)
    scored = sum(counts[label] for label in LABELS)
    eligible = len(rows)
    signed = (counts["POSITIVE"] - counts["NEGATIVE"]) / scored if scored else None
    return PeriodMetrics(
        eligible=eligible,
        predicted=sum(r.get("label") is not None for r in rows),
        scored=scored,
        abstained=counts["ABSTAIN"],
        failed=counts["ERROR"],
        missing=counts[None],
        counts={label: counts[label] for label in LABELS},
        coverage=scored / eligible if eligible else None,
        positive_rate=counts["POSITIVE"] / scored if scored else None,
        negative_rate=counts["NEGATIVE"] / scored if scored else None,
        sentiment=signed,
        health_index=50 * (1 + signed) if scored >= minimum_support else None,
        by_source=dict(Counter(r["source"] for r in rows)),
    )


def load_period(db, brand, model_version, start, end, synthetic=False):
    return [
        dict(r)
        for r in db.execute(
            """SELECT m.id,m.source,m.source_detail,m.timestamp,p.label
      FROM mentions_v2 m LEFT JOIN predictions_v2 p ON m.id=p.mention_id AND p.model_version=? AND p.input_fingerprint=m.fingerprint
      WHERE m.brand=? AND m.timestamp>=? AND m.timestamp<? AND m.synthetic=?""",
            (model_version, brand.casefold(), start, end, int(synthetic)),
        )
    ]
