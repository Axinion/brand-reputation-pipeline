"""Private data and public report contracts."""

import hashlib
import json
from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from scrapers.normalizer import NORMALIZATION_VERSION, clean_text, is_useful

LABELS = ("NEGATIVE", "NEUTRAL", "POSITIVE")


def now_utc():
    return datetime.now(timezone.utc).isoformat()


def stable_id(*parts):
    return hashlib.sha256(
        json.dumps(parts, ensure_ascii=False, separators=(",", ":")).encode()
    ).hexdigest()


def utc(value):
    if not value:
        raise ValueError("missing_timestamp")
    dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    if dt.tzinfo is None:
        raise ValueError("timezone_required")
    return dt.astimezone(timezone.utc).isoformat()


class Mention(BaseModel):
    model_config = ConfigDict(extra="forbid")
    brand: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9 _-]{0,63}$")
    source: Literal["reddit", "news", "app_review", "fixture"]
    source_detail: str = Field(min_length=1, max_length=200)
    native_id: str = Field(min_length=1, max_length=2048)
    text: str = Field(min_length=1, max_length=100000)
    timestamp: str
    ingested_at: str = Field(default_factory=now_utc)
    url: str = ""
    rating: int | None = Field(default=None, ge=1, le=5, strict=True)
    engagement_score: float | None = None
    language: Literal["en"] = "en"
    provenance: str = Field(min_length=1, max_length=1000)
    synthetic: bool = False
    normalization_version: str = NORMALIZATION_VERSION

    @field_validator("timestamp", "ingested_at")
    @classmethod
    def timestamp_valid(cls, value):
        return utc(value)

    @field_validator("url")
    @classmethod
    def url_valid(cls, value):
        if value and not value.startswith("https://"):
            raise ValueError("https_reference_required")
        return value

    @model_validator(mode="after")
    def validate_record(self):
        if not is_useful(self.text):
            raise ValueError("empty_deleted_or_spam")
        if self.rating is not None and (
            self.source != "app_review" or self.source_detail not in {"google_play", "app_store"}
        ):
            raise ValueError("rating_requires_review_source")
        if self.source == "fixture" and not self.synthetic:
            raise ValueError("fixture_requires_synthetic_flag")
        return self

    @property
    def id(self):
        return stable_id(
            "mention-v2", self.brand.casefold(), self.source, self.source_detail, self.native_id
        )

    @property
    def normalized_text(self):
        return clean_text(self.text)

    @property
    def fingerprint(self):
        return stable_id(NORMALIZATION_VERSION, self.normalized_text.casefold())


class Prediction(BaseModel):
    model_config = ConfigDict(extra="forbid")
    mention_id: str
    model_version: str
    label: Literal["NEGATIVE", "NEUTRAL", "POSITIVE", "ABSTAIN", "ERROR"]
    probabilities: dict[str, float] = Field(default_factory=dict)
    confidence: float | None = None
    reason: str | None = None
    truncated: bool = False
    inferred_at: str = Field(default_factory=now_utc)
    preprocessing_version: str = NORMALIZATION_VERSION

    @model_validator(mode="after")
    def valid_probabilities(self):
        import math

        if self.probabilities:
            p = self.probabilities
            if (
                set(p) != set(LABELS)
                or any(not math.isfinite(x) or not 0 <= x <= 1 for x in p.values())
                or abs(sum(p.values()) - 1) > 1e-5
            ):
                raise ValueError("invalid_probabilities")
            if self.label in LABELS and self.label != max(p, key=p.get):
                raise ValueError("label_probability_mismatch")
        if self.label in LABELS and not self.probabilities:
            raise ValueError("probabilities_required")
        if self.label in {"ABSTAIN", "ERROR"} and not self.reason:
            raise ValueError("reason_required")
        self.confidence = max(self.probabilities.values()) if self.probabilities else None
        return self


class PeriodMetrics(BaseModel):
    eligible: int = 0
    predicted: int = 0
    scored: int = 0
    abstained: int = 0
    failed: int = 0
    missing: int = 0
    counts: dict[str, int] = Field(default_factory=lambda: dict.fromkeys(LABELS, 0))
    coverage: float | None = None
    positive_rate: float | None = None
    negative_rate: float | None = None
    sentiment: float | None = None
    health_index: float | None = None
    by_source: dict[str, int] = Field(default_factory=dict)

    @model_validator(mode="after")
    def consistent_counts(self):
        import math

        if any(
            value is not None and not math.isfinite(value)
            for value in (
                self.coverage,
                self.positive_rate,
                self.negative_rate,
                self.sentiment,
                self.health_index,
            )
        ):
            raise ValueError("nonfinite period metric")
        values = [
            self.eligible,
            self.predicted,
            self.scored,
            self.abstained,
            self.failed,
            self.missing,
            *self.counts.values(),
            *self.by_source.values(),
        ]
        if set(self.counts) != set(LABELS) or any(v < 0 for v in values):
            raise ValueError("invalid period counts")
        if (
            sum(self.counts.values()) != self.scored
            or self.predicted != self.scored + self.abstained + self.failed
            or self.eligible != self.predicted + self.missing
            or sum(self.by_source.values()) != self.eligible
        ):
            raise ValueError("inconsistent period denominators")
        expected = {
            "coverage": self.scored / self.eligible if self.eligible else None,
            "positive_rate": self.counts["POSITIVE"] / self.scored if self.scored else None,
            "negative_rate": self.counts["NEGATIVE"] / self.scored if self.scored else None,
            "sentiment": (self.counts["POSITIVE"] - self.counts["NEGATIVE"]) / self.scored
            if self.scored
            else None,
        }
        for name, value in expected.items():
            actual = getattr(self, name)
            if (
                (actual is None) != (value is None)
                or actual is not None
                and abs(actual - value) > 1e-8
            ):
                raise ValueError("inconsistent period rates")
        if self.health_index is not None and (
            self.sentiment is None or abs(self.health_index - 50 * (1 + self.sentiment)) > 1e-8
        ):
            raise ValueError("inconsistent heuristic index")
        return self


class ReportSummary(BaseModel):
    schema_version: int = 2
    brand: str
    run_id: str
    status: Literal["complete", "degraded"]
    mode: Literal["demo", "live"]
    as_of: str
    generated_at: str
    period_start: str
    previous_start: str
    model_version: str
    model_checkpoint: str | None = None
    current: PeriodMetrics
    previous: PeriodMetrics
    health_change: float | None = None
    source_status: dict[str, dict] = Field(default_factory=dict)
    freshness: dict[str, str | None] = Field(default_factory=dict)
    evidence_ids: list[str] = Field(default_factory=list)
    daily: list[dict] = Field(default_factory=list)
    aspects: dict = Field(default_factory=dict)
    aspect_status: dict = Field(default_factory=dict)
    alerts: list[dict] = Field(default_factory=list)
    monitoring: dict = Field(default_factory=dict)
    narrative_mode: str = "deterministic"
    narrative_reason: str = "external narrative disabled"
    limitations: list[str] = Field(default_factory=list)
