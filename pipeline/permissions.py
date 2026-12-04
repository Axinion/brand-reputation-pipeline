"""Validate recorded owner permissions; this records attestations, not legal approval."""

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from pipeline.contracts import utc

USES = {"collect", "infer", "annotate", "publish_aggregates"}


class SourcePermission(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source: Literal["news", "reddit", "google_play", "app_store", "approved_export"]
    status: Literal["pending", "approved", "denied"] = "pending"
    access_method: str
    terms_url: str
    allowed_uses: set[Literal["collect", "infer", "annotate", "publish_aggregates"]] = Field(
        default_factory=set
    )
    reviewed_by: str | None = None
    reviewed_at: str | None = None
    expires_at: str | None = None
    evidence_reference: str | None = None
    retention_days: int | None = Field(default=None, ge=1, le=3650)
    dataset_sha256: str | None = None
    notes: str = ""

    @model_validator(mode="after")
    def approved_evidence(self):
        if not self.terms_url.startswith("https://"):
            raise ValueError("HTTPS terms reference required")
        if self.status == "approved":
            if not all(
                [
                    self.reviewed_by,
                    self.reviewed_at,
                    self.expires_at,
                    self.evidence_reference,
                    self.retention_days,
                    self.allowed_uses,
                ]
            ):
                raise ValueError("approval evidence is incomplete")
            if datetime.fromisoformat(utc(self.expires_at)) <= datetime.fromisoformat(
                utc(self.reviewed_at)
            ):
                raise ValueError("invalid approval interval")
            if self.source == "approved_export" and (
                self.dataset_sha256 is None
                or len(self.dataset_sha256) != 64
                or any(c not in "0123456789abcdef" for c in self.dataset_sha256)
            ):
                raise ValueError("approved export requires exact dataset SHA-256")
        return self


def permission(path, source, uses, dataset_path=None, now=None):
    now = now or datetime.now(timezone.utc)
    raw = Path(path).read_bytes()
    data = json.loads(raw)
    if data.get("schema_version") != 1:
        raise ValueError("unsupported permissions schema")
    entries = [SourcePermission.model_validate(p) for p in data["sources"]]
    if len({p.source for p in entries}) != len(entries):
        raise ValueError("duplicate source permission")
    selected = next((p for p in entries if p.source == source), None)
    if not selected or selected.status != "approved":
        raise PermissionError(f"{source}: permission pending or denied")
    if not set(uses) <= selected.allowed_uses:
        raise PermissionError(f"{source}: requested use not approved")
    if (
        not datetime.fromisoformat(utc(selected.reviewed_at))
        <= now
        < datetime.fromisoformat(utc(selected.expires_at))
    ):
        raise PermissionError(f"{source}: approval expired or not yet active")
    if selected.dataset_sha256:
        if (
            dataset_path is None
            or hashlib.sha256(Path(dataset_path).read_bytes()).hexdigest()
            != selected.dataset_sha256
        ):
            raise PermissionError("dataset does not match approved content hash")
    return {
        "source": source,
        "uses": sorted(uses),
        "policy_sha256": hashlib.sha256(raw).hexdigest(),
        "retention_days": selected.retention_days,
    }


def enforce_live_permissions(settings, input_path=None):
    if not settings.data_rights_confirmed:
        raise PermissionError(
            "live processing requires explicit owner confirmation and a valid permission record"
        )
    sources = ["approved_export"] if input_path else list(settings.enabled_sources)
    if not sources:
        raise PermissionError("no approved input source selected")
    return [
        permission(
            settings.permissions_path,
            source,
            {"infer"} if input_path else {"collect", "infer"},
            input_path,
        )
        for source in sources
    ]


def audit(path):
    raw = Path(path).read_bytes()
    data = json.loads(raw)
    if data.get("schema_version") != 1:
        raise ValueError("unsupported permissions schema")
    entries = [SourcePermission.model_validate(p) for p in data["sources"]]
    if len({p.source for p in entries}) != len(entries):
        raise ValueError("duplicate source permission")
    return {
        "schema_version": 1,
        "policy_sha256": hashlib.sha256(raw).hexdigest(),
        "source_status": {p.source: p.status for p in entries},
        "approved_sources": sum(p.status == "approved" for p in entries),
        "note": "A valid file records owner evidence; it does not establish or grant legal rights.",
    }


if __name__ == "__main__":
    import argparse

    p = argparse.ArgumentParser()
    p.add_argument("--manifest", default=str(Path(__file__).with_name("source_permissions.json")))
    a = p.parse_args()
    print(json.dumps(audit(a.manifest), indent=2))
