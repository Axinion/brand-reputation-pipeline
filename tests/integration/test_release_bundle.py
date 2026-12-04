import json

import pytest

from config import Settings
from pipeline.release import prepare, verify
from pipeline.runner import run


def test_release_has_no_raw_data_and_detects_tampering(tmp_path):
    summary = run(Settings(db_path=tmp_path / "demo.db", output_dir=tmp_path / "reports"))
    path = tmp_path / "summary.json"
    path.write_text(summary.model_dump_json())
    bundle = tmp_path / "bundle"
    manifest = prepare(path, bundle)
    assert (
        verify(bundle)["raw_rows"] == 0
        and manifest["status"] == "prepared_not_approved_or_deployed"
    )
    assert "USER 10001:10001" in (bundle / "Dockerfile").read_text()
    assert "@sha256:" in manifest["base_image"]
    assert not list(bundle.rglob("*.csv")) and not list(bundle.rglob("*.safetensors"))
    assert not list(bundle.rglob("source_permissions.json"))
    (bundle / "source/config.py").write_text("tampered")
    with pytest.raises(ValueError, match="hash"):
        verify(bundle)
    with pytest.raises(FileExistsError):
        prepare(path, bundle)


def test_release_rejects_live_mode_and_path_traversal(tmp_path):
    summary = run(Settings(db_path=tmp_path / "demo.db", output_dir=tmp_path / "reports"))
    path = tmp_path / "summary.json"
    path.write_text(summary.model_copy(update={"mode": "live"}).model_dump_json())
    with pytest.raises(PermissionError):
        prepare(path, tmp_path / "blocked")
    path.write_text(summary.model_dump_json())
    bundle = tmp_path / "bundle"
    prepare(path, bundle)
    manifest = json.loads((bundle / "release-manifest.json").read_text())
    manifest["files"]["../../escape"] = "0" * 64
    (bundle / "release-manifest.json").write_text(json.dumps(manifest))
    with pytest.raises(ValueError, match="unsafe"):
        verify(bundle)
