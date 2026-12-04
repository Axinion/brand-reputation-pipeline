"""Descriptive distribution changes, not evidence of accuracy degradation."""


def total_variation(current, previous):
    a = sum(current.values())
    b = sum(previous.values())
    if not a or not b:
        return None
    return 0.5 * sum(
        abs(current.get(k, 0) / a - previous.get(k, 0) / b)
        for k in current.keys() | previous.keys()
    )


def compare_summaries(current, previous=None):
    return {
        "label_distribution_total_variation": total_variation(
            current.current.counts, previous.current.counts
        )
        if previous
        else None,
        "source_distribution_total_variation": total_variation(
            current.current.by_source, previous.current.by_source
        )
        if previous
        else None,
        "model_version_changed": current.model_version != previous.model_version
        if previous
        else None,
        "note": "Descriptive monitoring only; labeled outcomes are required to infer model degradation.",
    }
