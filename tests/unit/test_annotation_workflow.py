import csv
import json

import pytest

from evaluation.annotation_workflow import compare, create_packet, freeze, read_annotations
from nlp.evaluator import validate_splits


def dataset(tmp_path):
    path = tmp_path / "synthetic.json"
    records = [
        dict(
            id=str(i),
            source="fixture",
            language="en",
            text=(
                "=DANGER() text" if i == 0 else f"Original software verification phrase number {i}"
            ),
            synthetic=True,
            predicted_label="SHOULD NOT EXPORT",
            true_label="SHOULD NOT EXPORT",
            rating=5,
        )
        for i in range(10)
    ]
    path.write_text(json.dumps({"records": records}))
    return path


def fill(path, annotator, disagree=False):
    with path.open(newline="") as f:
        rows = list(csv.DictReader(f))
    fields = list(rows[0])
    for i, row in enumerate(rows):
        row.update(
            overall_label="NEGATIVE" if disagree and i == 0 else "POSITIVE",
            ambiguous="NO",
            aspect_spans_json="[]",
            annotator=annotator,
        )
    with path.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    return rows


def test_blind_packet_agreement_and_freeze(tmp_path):
    source = dataset(tmp_path)
    packet = tmp_path / "packet"
    with pytest.raises(PermissionError):
        create_packet(source, tmp_path / "denied")
    info = create_packet(source, packet, synthetic_demo=True)
    assert info["selected"] == 10 and info["status"] == "synthetic_engineering_demo_only"
    with (packet / "annotator-a.csv").open() as f:
        rows = list(csv.DictReader(f))
    assert (
        rows[0]["overall_label"] == ""
        and not {"predicted_label", "true_label", "rating"} & rows[0].keys()
    )
    assert any(row["text"].startswith("'=DANGER") for row in rows)
    fill(packet / "annotator-a.csv", "TEST A")
    fill(packet / "annotator-b.csv", "TEST B")
    report = compare(
        packet, packet / "annotator-a.csv", packet / "annotator-b.csv", tmp_path / "review"
    )
    assert report["raw_agreement"] == 1 and report["cohen_kappa"] is None
    stats = freeze(
        packet, packet / "annotator-a.csv", packet / "annotator-b.csv", tmp_path / "gold.json"
    )
    data = json.loads((tmp_path / "gold.json").read_text())
    validate_splits(data["records"])
    assert stats["synthetic"] is True and stats["aspect_gold_complete"]
    assert data["provenance"]["source_permissions"]["human_gold"] is False
    assert len(data["provenance"]["source_dataset_sha256"]) == 64
    assert sorted(stats["split_counts"].values()) == [2, 2, 6]


def test_disagreement_needs_human_adjudication(tmp_path):
    packet = tmp_path / "packet"
    create_packet(dataset(tmp_path), packet, synthetic_demo=True)
    fill(packet / "annotator-a.csv", "TEST A")
    fill(packet / "annotator-b.csv", "TEST B", disagree=True)
    report = compare(
        packet, packet / "annotator-a.csv", packet / "annotator-b.csv", tmp_path / "review"
    )
    assert report["disagreements"] == 1 and report["raw_agreement"] == 0.9
    with pytest.raises(ValueError, match="adjudication"):
        freeze(
            packet, packet / "annotator-a.csv", packet / "annotator-b.csv", tmp_path / "gold.json"
        )
    rows = fill(tmp_path / "review/adjudication.csv", "TEST ADJUDICATOR")
    rows[0]["notes"] = "Synthetic software fixture resolution rationale"
    rows[0]["decision"] = "INCLUDE"
    path = tmp_path / "review/adjudication.csv"
    with path.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    rows[0]["annotator"] = "TEST A"
    with path.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    with pytest.raises(ValueError, match="adjudicator identity"):
        freeze(
            packet,
            packet / "annotator-a.csv",
            packet / "annotator-b.csv",
            tmp_path / "bad-gold.json",
            path,
        )
    rows[0]["annotator"] = "TEST ADJUDICATOR"
    with path.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    freeze(
        packet, packet / "annotator-a.csv", packet / "annotator-b.csv", tmp_path / "gold.json", path
    )
    assert json.loads((tmp_path / "gold.json").read_text())["provenance"]["adjudicated"] == 1
    fill(packet / "annotator-b.csv", "TEST A")
    with pytest.raises(ValueError, match="identit"):
        compare(packet, packet / "annotator-a.csv", packet / "annotator-b.csv", tmp_path / "other")


def test_text_tampering_and_incomplete_rows_rejected(tmp_path):
    packet = tmp_path / "packet"
    create_packet(dataset(tmp_path), packet, synthetic_demo=True)
    raw = json.loads((packet / "frozen-input.json").read_text())
    records = {r["id"]: r for r in raw["records"]}
    with pytest.raises(ValueError, match="incomplete"):
        read_annotations(packet / "annotator-a.csv", records)
    rows = fill(packet / "annotator-a.csv", "TEST A")
    rows[0]["text"] = "tampered"
    with (packet / "annotator-a.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    with pytest.raises(ValueError, match="changed"):
        read_annotations(packet / "annotator-a.csv", records)


def test_unresolvable_ambiguity_is_excluded_without_making_up_gold(tmp_path):
    packet = tmp_path / "packet"
    create_packet(dataset(tmp_path), packet, synthetic_demo=True, seed=7)
    fill(packet / "annotator-a.csv", "TEST A")
    fill(packet / "annotator-b.csv", "TEST B", disagree=True)
    compare(packet, packet / "annotator-a.csv", packet / "annotator-b.csv", tmp_path / "review")
    path = tmp_path / "review/adjudication.csv"
    rows = fill(path, "TEST ADJUDICATOR")
    excluded_id = rows[0]["id"]
    rows[0].update(
        decision="EXCLUDE",
        overall_label="",
        ambiguous="YES",
        notes="Synthetic fixture: ambiguity cannot be resolved",
    )
    with path.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    result = freeze(
        packet, packet / "annotator-a.csv", packet / "annotator-b.csv", tmp_path / "gold.json", path
    )
    assert result["excluded_examples"] == 1 and result["records"] == 9
    output = json.loads((tmp_path / "gold.json").read_text())
    assert excluded_id not in {r["id"] for r in output["records"]}
    assert output["provenance"]["split_seed"] == 7
    with pytest.raises(ValueError, match="frozen"):
        freeze(
            packet,
            packet / "annotator-a.csv",
            packet / "annotator-b.csv",
            tmp_path / "other.json",
            path,
            seed=42,
        )


def test_approved_input_binding_and_annotation_spans(tmp_path):
    import hashlib

    source = dataset(tmp_path)
    data = json.loads(source.read_text())
    for row in data["records"]:
        row["synthetic"] = False
    source.write_text(json.dumps(data))
    entry = dict(
        source="approved_export",
        status="approved",
        access_method="SYNTHETIC TEST APPROVAL",
        terms_url="https://example.com/test",
        allowed_uses=["annotate"],
        reviewed_by="TEST ONLY",
        reviewed_at="2026-01-01T00:00:00Z",
        expires_at="2099-01-01T00:00:00Z",
        evidence_reference="Test only; not a real permission",
        retention_days=7,
        dataset_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
    )
    policy = tmp_path / "policy.json"
    policy.write_text(json.dumps(dict(schema_version=1, sources=[entry])))
    packet = tmp_path / "packet"
    create_packet(source, packet, policy)
    raw = json.loads((packet / "frozen-input.json").read_text())
    records = {r["id"]: r for r in raw["records"]}
    path = packet / "annotator-a.csv"
    rows = fill(path, "TEST A")
    rows[0]["aspect_spans_json"] = json.dumps(
        [dict(start=0, end=1, category="quality", label="POSITIVE")]
    )
    rows[0]["error_slices_json"] = '["short"]'

    def write():
        with path.open("w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=rows[0].keys())
            writer.writeheader()
            writer.writerows(rows)

    write()
    parsed = read_annotations(path, records)
    assert parsed[rows[0]["id"]]["slices"] == ["short"]
    rows[0]["aspect_spans_json"] = json.dumps(
        [dict(start=0, end=99999, category="quality", label="POSITIVE")]
    )
    write()
    with pytest.raises(ValueError, match="span"):
        read_annotations(path, records)
