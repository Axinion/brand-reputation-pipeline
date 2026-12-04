"""Offline history pattern scan. Reports hashes/counts, never matched credentials or content."""

import hashlib
import json
import re
import subprocess
from pathlib import Path

PATTERNS = {
    "aws_access_id": rb"AKIA[0-9A-Z]{16}",
    "github_token": rb"(?:ghp_|github_pat_)[A-Za-z0-9_]{30,}",
    "groq_key": rb"gsk_[A-Za-z0-9]{30,}",
    "slack_webhook": rb"https://hooks\.slack\.com/services/T[A-Z0-9]{8,}/B[A-Z0-9]{8,}/[A-Za-z0-9]{20,}",
    "private_key": rb"-----BEGIN (?:RSA |OPENSSH |EC )?PRIVATE KEY-----",
}


def scan(output):
    objects = subprocess.check_output(["git", "rev-list", "--objects", "--all"]).splitlines()
    findings = []
    blobs = 0
    total_bytes = 0
    for line in objects:
        fields = line.split(b" ", 1)
        if len(fields) < 2:
            continue
        oid, path = fields
        kind = subprocess.check_output(["git", "cat-file", "-t", oid]).strip()
        if kind != b"blob":
            continue
        data = subprocess.check_output(["git", "cat-file", "blob", oid])
        blobs += 1
        total_bytes += len(data)
        for name, pattern in PATTERNS.items():
            matches = re.findall(pattern, data)
            if matches:
                findings.append(
                    {
                        "blob": oid.decode(),
                        "path": path.decode(errors="replace"),
                        "category": name,
                        "count": len(matches),
                        "match_hashes": sorted({hashlib.sha256(m).hexdigest() for m in matches}),
                    }
                )
    pii = {}
    for path in [
        Path("nlp/manual_labels.csv"),
        *Path("outputs").glob("*.html"),
        Path("data/brand_mentions.db"),
    ]:
        data = path.read_bytes()
        emails = len(re.findall(rb"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b", data))
        if emails:
            pii[str(path)] = {"email_like_strings": emails}
    result = {
        "scope": "All reachable Git blobs; finite credential pattern scan, not a comprehensive secret/privacy certification",
        "blobs": blobs,
        "bytes": total_bytes,
        "credential_findings": findings,
        "pii_heuristic": pii,
        "privacy_note": "Source text may contain personal information beyond these patterns; historical data remains unapproved for redistribution.",
    }
    Path(output).write_text(json.dumps(result, indent=2) + "\n")
    print(
        json.dumps(
            {"blobs": blobs, "credential_findings": len(findings), "pii_artifacts": len(pii)}
        )
    )


if __name__ == "__main__":
    import argparse

    p = argparse.ArgumentParser()
    p.add_argument("--output", default="runtime/security-history.json")
    a = p.parse_args()
    scan(a.output)
