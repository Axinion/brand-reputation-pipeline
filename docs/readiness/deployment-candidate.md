# Reviewable deployment candidate

A concrete synthetic-only bundle was prepared and hash-verified locally. It contains 50 files, a pinned official Python image digest, a UID 10001 Dockerfile and an aggregate-only SQLite snapshot with **zero raw mention, prediction or aspect rows**. It contains no source permission evidence, model weights, raw CSVs or credentials. Evidence: [verification](../evidence/release-bundle-verification.json) and [manifest](../evidence/release-bundle-manifest.json). Local generated files live under ignored `runtime/readiness-release-bundle-final`.

```bash
mkdir -p runtime/release-source
brand-pipeline demo --db runtime/release-source/mentions.db \
  --output runtime/release-source/reports > runtime/release-source/summary.json
brand-pipeline prepare-release --summary runtime/release-source/summary.json \
  --destination runtime/release-bundle
brand-pipeline verify-release --directory runtime/release-bundle
# Local Docker verification, when Docker is installed:
docker build -t brand-reputation:review runtime/release-bundle
docker run --rm --read-only --tmpfs /tmp -p 127.0.0.1:8000:8000 brand-reputation:review
```

Create `runtime/release-source` before redirecting the demo output. Commands refuse existing release destinations. The manifest hashes the copied source and lock, so dirty-checkout changes are identifiable by file hashes even when source_commit names the last commit. Verification detects tampering; it is not a signed provenance attestation. Build only a trusted, reviewed bundle. The base digest pins content but does not certify absence of vulnerabilities; repeat dependency/image review before release.

The immutable demo period is December 1–2, 2026. `/health/live` checks the process; `/health/ready` can return 503 when historical data ages. This is truthful freshness reporting, not a failed container. An immutable release does not receive later workflow artifacts automatically. Refresh requires a newly reviewed snapshot/image; preserve the prior verified bundle/image for rollback.

**Owner decisions pending:** leave code license undecided as requested; choose a target account/service and approve its cost/exposure; explicitly authorize deployment of the reviewed commit/image. No public deployment, release tag, merge, paid resource, source activation or external alert was performed. The candidate currently supports synthetic publication only. Real-data release additionally needs provider publication permission, privacy/retention review, independent ML validation and separate release approval. Render configuration remains a reviewed example, not a deployed service.
