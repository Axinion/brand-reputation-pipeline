"""Prediction-blind two-annotator packets, disagreement review and frozen consensus gold."""

import csv
import hashlib
import json
import random
from collections import Counter
from pathlib import Path

from nlp.taxonomy import TAXONOMY
from pipeline.contracts import LABELS, stable_id
from pipeline.permissions import permission
from scrapers.normalizer import clean_text

FIELDS = [
    "id",
    "source",
    "language",
    "text",
    "overall_label",
    "ambiguous",
    "aspect_spans_json",
    "error_slices_json",
    "annotator",
    "notes",
]


def csv_text(text):
    return "'" + text if text.lstrip().startswith(("=", "+", "-", "@")) else text


def _write_csv(path, rows, fields=FIELDS):
    with Path(path).open("x", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def create_packet(
    dataset, output, permissions_path=None, per_source=100, seed=42, synthetic_demo=False
):
    if not 1 <= per_source <= 1000:
        raise ValueError("per-source outside [1,1000]")
    raw = Path(dataset).read_bytes()
    data = json.loads(raw)
    records = data["records"]
    if synthetic_demo:
        if not records or any(r.get("synthetic") is not True for r in records):
            raise ValueError("synthetic demo requires exclusively explicit synthetic records")
        rights = {"mode": "synthetic_demo", "human_gold": False}
    else:
        if permissions_path is None:
            raise PermissionError("owner-approved dataset permissions file required")
        rights = permission(permissions_path, "approved_export", {"annotate"}, dataset)
        if any(r.get("synthetic") for r in records):
            raise ValueError("synthetic records excluded from human gold packets")
    groups = {}
    seen = set()
    native_seen = set()
    for row in records:
        if (
            not isinstance(row.get("text"), str)
            or not row["text"].strip()
            or not row.get("id")
            or not row.get("source")
        ):
            raise ValueError("invalid annotation input")
        text = clean_text(row["text"])
        if (
            not text
            or row["source"]
            not in {
                "news",
                "reddit",
                "app_review",
                "google_play",
                "app_store",
                "fixture",
                "approved_export",
            }
            or row.get("language", "unknown") != "en"
        ):
            raise ValueError("unsupported source/language or empty annotation text")
        native = stable_id(row["source"], row["id"])
        if native in native_seen:
            raise ValueError("duplicate native item in annotation input")
        native_seen.add(native)
        identity = stable_id(row["id"], row["source"], text)
        if identity in seen:
            raise ValueError("duplicate annotation input identity")
        seen.add(identity)
        # Predictions, confidence, ratings and historic labels never enter the frozen packet.
        record = {
            "id": identity,
            "native_id": stable_id(row["source"], row["id"]),
            "source": row["source"],
            "language": row.get("language", "unknown"),
            "text": text,
            "cluster_id": stable_id(text.casefold()),
            "synthetic": synthetic_demo,
        }
        if row.get("timestamp"):
            record["timestamp"] = row["timestamp"]
        groups.setdefault(record["source"], []).append(record)
    rng = random.Random(seed)
    selected = []
    for source in sorted(groups):
        choices = sorted(groups[source], key=lambda r: r["id"])
        selected.extend(rng.sample(choices, min(per_source, len(choices))))
    selected.sort(key=lambda r: r["id"])
    clusters = sorted({r["cluster_id"] for r in selected}, key=lambda key: stable_id(seed, key))
    if len(clusters) < 5:
        raise ValueError("at least five independent clusters required")
    splits = {
        key: "train"
        if i < int(0.6 * len(clusters))
        else "dev"
        if i < int(0.8 * len(clusters))
        else "test"
        for i, key in enumerate(clusters)
    }
    for record in selected:
        record["split"] = splits[record["cluster_id"]]
    out = Path(output)
    if out.exists():
        raise FileExistsError("packet destination already exists")
    out.mkdir(parents=True)
    frozen = {"schema_version": 1, "synthetic": synthetic_demo, "records": selected}
    payload = json.dumps(frozen, ensure_ascii=False, indent=2) + "\n"
    (out / "frozen-input.json").write_text(payload)
    rows = [
        {key: value for key, value in r.items() if key in FIELDS} | {"text": csv_text(r["text"])}
        for r in selected
    ]
    for name in ("annotator-a.csv", "annotator-b.csv"):
        _write_csv(out / name, rows)
    manifest = {
        "schema_version": 1,
        "seed": seed,
        "source_dataset_sha256": hashlib.sha256(raw).hexdigest(),
        "frozen_sha256": hashlib.sha256(payload.encode()).hexdigest(),
        "selected": len(selected),
        "by_source": dict(Counter(r["source"] for r in selected)),
        "rights": rights,
        "synthetic": synthetic_demo,
        "status": "awaiting_independent_human_annotations"
        if not synthetic_demo
        else "synthetic_engineering_demo_only",
        "split_protocol": "hash-ranked exact normalized-text clusters, 60/20/20; no model tuning on eventual test labels",
    }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    return manifest


def _frozen(packet):
    packet = Path(packet)
    manifest = json.loads((packet / "manifest.json").read_text())
    raw = (packet / "frozen-input.json").read_bytes()
    if hashlib.sha256(raw).hexdigest() != manifest["frozen_sha256"]:
        raise ValueError("frozen annotation input changed")
    frozen = json.loads(raw)
    if frozen["synthetic"] != manifest["synthetic"] or any(
        r["synthetic"] != manifest["synthetic"] for r in frozen["records"]
    ):
        raise ValueError("annotation provenance mismatch")
    records = frozen["records"]
    return manifest, {r["id"]: r for r in records}


def read_annotations(path, records, adjudication=False):
    with Path(path).open(newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        expected_fields = FIELDS + ["decision"] if adjudication else FIELDS
        if reader.fieldnames != expected_fields:
            raise ValueError("annotation schema changed")
        rows = list(reader)
    result = {}
    for row in rows:
        if set(row) != set(expected_fields) or any(
            not isinstance(value, str) for value in row.values()
        ):
            raise ValueError("invalid annotation CSV cells")
        identity = row["id"]
        if identity not in records or identity in result:
            raise ValueError("unknown or duplicate annotation ID")
        original = records[identity]
        if any(
            row[k] != (csv_text(original[k]) if k == "text" else original[k])
            for k in ("source", "language", "text")
        ):
            raise ValueError("annotation input text or metadata changed")
        label = row["overall_label"].strip().upper()
        ambiguous = row["ambiguous"].strip().upper()
        excluded = adjudication and row.get("decision") == "EXCLUDE"
        if adjudication and row.get("decision") not in {"INCLUDE", "EXCLUDE"}:
            raise ValueError("adjudication decision must be INCLUDE or EXCLUDE")
        if (
            (label not in LABELS and not (excluded and label == ""))
            or ambiguous not in {"YES", "NO"}
            or not row["annotator"].strip()
        ):
            raise ValueError("incomplete human annotation")
        spans = None
        if row["aspect_spans_json"].strip():
            spans = json.loads(row["aspect_spans_json"])
            if not isinstance(spans, list):
                raise ValueError("aspect annotations must be a JSON list")
            seen = set()
            for span in spans:
                if (
                    set(span) != {"start", "end", "category", "label"}
                    or type(span["start"]) is not int
                    or type(span["end"]) is not int
                    or not 0 <= span["start"] < span["end"] <= len(original["text"])
                    or span["category"] not in set(TAXONOMY) | {"other"}
                    or span["label"] not in LABELS
                ):
                    raise ValueError("invalid gold aspect span")
                key = (span["start"], span["end"])
                if key in seen:
                    raise ValueError("duplicate gold span")
                seen.add(key)
            spans = sorted(spans, key=lambda s: (s["start"], s["end"]))
        slices = None
        if row["error_slices_json"].strip():
            slices = json.loads(row["error_slices_json"])
            if not isinstance(slices, list) or any(
                s
                not in {
                    "neutral",
                    "mixed",
                    "sarcasm",
                    "negation",
                    "short",
                    "long",
                    "truncated",
                    "unsupported_language",
                    "source_shift",
                }
                for s in slices
            ):
                raise ValueError("invalid error slice annotations")
            slices = sorted(set(slices))
        result[identity] = {
            "label": label,
            "excluded": excluded,
            "slices": slices,
            "ambiguous": ambiguous == "YES",
            "spans": spans,
            "annotator": row["annotator"].strip(),
            "notes": row["notes"],
        }
    if set(result) != set(records):
        raise ValueError("missing annotation rows")
    return result


def agreement(a, b):
    pairs = [
        (a[key]["label"], b[key]["label"])
        for key in a
        if not a[key]["ambiguous"] and not b[key]["ambiguous"]
    ]
    n = len(pairs)
    observed = sum(x == y for x, y in pairs) / n if n else None
    aa = Counter(x for x, y in pairs)
    bb = Counter(y for x, y in pairs)
    expected = sum(aa[label] * bb[label] for label in LABELS) / (n * n) if n else None
    kappa = (
        (observed - expected) / (1 - expected) if expected is not None and expected < 1 else None
    )
    return {
        "eligible_nonambiguous_pairs": n,
        "raw_agreement": observed,
        "cohen_kappa": kappa,
        "ambiguous_examples": sum(a[k]["ambiguous"] or b[k]["ambiguous"] for k in a),
        "note": "Agreement describes supplied annotator records; the tool cannot prove annotator independence or identity.",
    }


def compare(packet, a_path, b_path, output):
    manifest, records = _frozen(packet)
    a = read_annotations(a_path, records)
    b = read_annotations(b_path, records)
    if {r["annotator"] for r in a.values()} & {r["annotator"] for r in b.values()}:
        raise ValueError("annotator identities must be independent")
    disagreements = []
    for key in records:
        if (
            a[key]["label"] != b[key]["label"]
            or a[key]["ambiguous"]
            or b[key]["ambiguous"]
            or a[key]["spans"] != b[key]["spans"]
            or a[key]["slices"] != b[key]["slices"]
        ):
            disagreements.append(
                {
                    "id": key,
                    "source": records[key]["source"],
                    "language": records[key]["language"],
                    "text": csv_text(records[key]["text"]),
                    "overall_label": "",
                    "ambiguous": "",
                    "aspect_spans_json": "",
                    "annotator": "",
                    "notes": "",
                }
            )
    out = Path(output)
    if out.exists():
        raise FileExistsError("review destination already exists")
    out.mkdir(parents=True)
    report = agreement(a, b) | {
        "synthetic": manifest["synthetic"],
        "disagreements": len(disagreements),
        "records": len(records),
        "adjudication_required_ids": [r["id"] for r in disagreements],
    }
    (out / "agreement.json").write_text(json.dumps(report, indent=2) + "\n")
    _write_csv(out / "adjudication.csv", disagreements, fields=FIELDS + ["decision"])
    return report


def freeze(packet, a_path, b_path, output, adjudication_path=None, seed=None):
    manifest, records = _frozen(packet)
    a = read_annotations(a_path, records)
    b = read_annotations(b_path, records)
    if seed is not None and seed != manifest["seed"]:
        raise ValueError("split seed was frozen before annotation")
    seed = manifest["seed"]
    if {r["annotator"] for r in a.values()} & {r["annotator"] for r in b.values()}:
        raise ValueError("annotator identities must differ")
    conflicts = {
        k
        for k in records
        if a[k]["label"] != b[k]["label"]
        or a[k]["ambiguous"]
        or b[k]["ambiguous"]
        or a[k]["spans"] != b[k]["spans"]
        or a[k]["slices"] != b[k]["slices"]
    }
    decisions = {}
    if conflicts:
        if adjudication_path is None:
            raise ValueError("unresolved disagreements; human adjudication required")
        decisions = read_annotations(
            adjudication_path,
            {k: v for k, v in records.items() if k in conflicts},
            adjudication=True,
        )
        annotator_ids = {r["annotator"] for r in a.values()} | {r["annotator"] for r in b.values()}
        if annotator_ids & {r["annotator"] for r in decisions.values()}:
            raise ValueError("adjudicator identity must differ from both annotators")
        if any(
            (r["ambiguous"] and not r["excluded"]) or not r["notes"].strip()
            for r in decisions.values()
        ):
            raise ValueError("adjudication requires resolved ambiguity and a rationale")
    gold = []
    excluded = []
    for key, r in records.items():
        decision = decisions.get(key, a[key])
        if decision["excluded"]:
            excluded.append(
                {"id": key, "reason": decision["notes"], "adjudicator": decision["annotator"]}
            )
            continue
        gold.append(
            r
            | {
                "true_label": decision["label"],
                "split": r["split"],
                "slices": decision["slices"] or [],
                "slice_annotation_complete": decision["slices"] is not None,
                "aspect_gold": decision["spans"],
                "annotators": [a[key]["annotator"], b[key]["annotator"]],
                "adjudicator": decision["annotator"] if key in decisions else None,
                "annotation_status": ("synthetic_" if manifest["synthetic"] else "human_")
                + ("adjudicated" if key in decisions else "two_annotator_agreement"),
            }
        )
    from nlp.evaluator import validate_splits

    validate_splits(gold)
    data = {
        "synthetic": manifest["synthetic"],
        "label_source": "synthetic software-test annotations"
        if manifest["synthetic"]
        else "owner-supplied independent human annotations; identity/rights require owner verification",
        "provenance": {
            "packet_sha256": manifest["frozen_sha256"],
            "source_dataset_sha256": manifest["source_dataset_sha256"],
            "source_permissions": manifest["rights"],
            "agreement": agreement(a, b),
            "adjudicated": len(decisions),
            "input_examples": len(records),
            "excluded_examples": excluded,
            "annotation_files_sha256": [
                hashlib.sha256(Path(p).read_bytes()).hexdigest()
                for p in [a_path, b_path] + ([adjudication_path] if adjudication_path else [])
            ],
            "split_seed": seed,
            "split_strategy": "hash-ranked exact duplicate clusters; not a temporal generalization study",
        },
        "records": gold,
    }
    path = Path(output)
    with path.open("x", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
        f.write("\n")
    return {
        "records": len(gold),
        "synthetic": manifest["synthetic"],
        "split_counts": dict(Counter(r["split"] for r in gold)),
        "class_counts": dict(Counter(r["true_label"] for r in gold)),
        "aspect_gold_complete": all(r["aspect_gold"] is not None for r in gold),
        "slice_annotations_complete": all(r["slice_annotation_complete"] for r in gold),
        "excluded_examples": len(excluded),
    }


def main():
    import argparse

    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="command", required=True)
    c = sub.add_parser("create")
    c.add_argument("--input", required=True)
    c.add_argument("--output", required=True)
    c.add_argument("--permissions")
    c.add_argument("--per-source", type=int, default=100)
    c.add_argument("--synthetic-demo", action="store_true")
    for name in ("compare", "freeze"):
        c = sub.add_parser(name)
        c.add_argument("--packet", required=True)
        c.add_argument("--a", required=True)
        c.add_argument("--b", required=True)
        c.add_argument("--output", required=True)
        if name == "freeze":
            c.add_argument("--adjudication")
    args = p.parse_args()
    if args.command == "create":
        result = create_packet(
            args.input,
            args.output,
            args.permissions,
            args.per_source,
            synthetic_demo=args.synthetic_demo,
        )
    elif args.command == "compare":
        result = compare(args.packet, args.a, args.b, args.output)
    else:
        result = freeze(args.packet, args.a, args.b, args.output, args.adjudication)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
