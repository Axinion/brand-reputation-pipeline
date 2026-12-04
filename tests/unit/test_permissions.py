import hashlib
import json
from datetime import datetime, timezone

import pytest

from config import Settings
from pipeline.permissions import audit, enforce_live_permissions, permission


def test_source_permissions_do_not_self_approve(tmp_path):
    p = tmp_path / "rights.json"
    entry = dict(
        source="news",
        status="pending",
        access_method="fixture",
        terms_url="https://example.com/terms",
        allowed_uses=[],
    )
    p.write_text(json.dumps(dict(schema_version=1, sources=[entry])))
    assert audit(p)["approved_sources"] == 0
    with pytest.raises(PermissionError):
        permission(p, "news", {"infer"})
    entry |= dict(
        status="approved",
        allowed_uses=["infer"],
        reviewed_by="TEST FIXTURE ONLY",
        reviewed_at="2026-01-01T00:00:00Z",
        expires_at="2027-01-01T00:00:00Z",
        evidence_reference="Synthetic test evidence, not a real approval",
        retention_days=30,
    )
    p.write_text(json.dumps(dict(schema_version=1, sources=[entry])))
    now = datetime(2026, 12, 4, tzinfo=timezone.utc)
    assert permission(p, "news", {"infer"}, now=now)["retention_days"] == 30
    with pytest.raises(PermissionError):
        permission(p, "news", {"collect"}, now=now)
    with pytest.raises(PermissionError):
        permission(p, "news", {"infer"}, now=datetime(2028, 1, 1, tzinfo=timezone.utc))
    with pytest.raises(PermissionError):
        enforce_live_permissions(Settings(), None)


def test_export_approval_binds_exact_file(tmp_path):
    content = tmp_path / "input.json"
    content.write_text("[]")
    entry = dict(
        source="approved_export",
        status="approved",
        access_method="synthetic fixture",
        terms_url="https://example.com/test",
        allowed_uses=["annotate"],
        reviewed_by="TEST ONLY",
        reviewed_at="2026-01-01T00:00:00Z",
        expires_at="2099-01-01T00:00:00Z",
        evidence_reference="test",
        retention_days=7,
        dataset_sha256=hashlib.sha256(content.read_bytes()).hexdigest(),
    )
    path = tmp_path / "rights.json"
    path.write_text(json.dumps(dict(schema_version=1, sources=[entry])))
    permission(path, "approved_export", {"annotate"}, content)
    content.write_text("[1]")
    with pytest.raises(PermissionError):
        permission(path, "approved_export", {"annotate"}, content)


def test_invalid_manifests_cannot_authorize_a_source(tmp_path):
    from pydantic import ValidationError

    from pipeline.permissions import SourcePermission

    base = dict(
        source="news",
        status="approved",
        access_method="test",
        terms_url="https://example.com/test",
        allowed_uses=["infer"],
    )
    with pytest.raises(ValidationError):
        SourcePermission(**base)
    with pytest.raises(ValidationError):
        SourcePermission(**(base | {"terms_url": "http://example.com"}))
    p = tmp_path / "unsupported.json"
    p.write_text(json.dumps({"schema_version": 999, "sources": []}))
    with pytest.raises(ValueError):
        audit(p)
    entry = base | dict(status="pending")
    p.write_text(json.dumps(dict(schema_version=1, sources=[entry, entry])))
    with pytest.raises(ValueError, match="duplicate"):
        permission(p, "news", {"infer"})
    with pytest.raises(ValueError, match="duplicate"):
        audit(p)
