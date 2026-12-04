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
