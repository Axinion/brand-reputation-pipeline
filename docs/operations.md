# Operations, reproducibility and rollback

## Environments and supported execution

Python 3.11.11 on macOS arm64 was executed. CPU model inference, independently installed API environment, package wheel CLI from `/private/tmp`, full pytest suite, dependency checks and optional Prefect flow have actual evidence. Hosted Linux CI and Docker runtime passed for the prior upgrade; the latest checks are linked in the readiness follow-up. Docker CLI is unavailable locally. MPS/CUDA are explicit options with capability checks, not verified hardware support. Do not infer cross-platform success from a successful resolver.

One source of direct dependency truth is `pyproject.toml`. Generated locks:

- `requirements.lock`: API and keyless demo.
- `requirements-dev.lock`: API + tooling.
- `requirements-test.lock`: tooling + lightweight evaluation; CI default.
- `requirements-worker.lock`: tested macOS CPU NLP + evaluation + Prefect + tooling.
- `requirements-worker-linux.lock`: Linux x86_64 CPU variant with an official direct wheel URL and SHA-256; actual hosted runtime passed.

Compatibility requirement files include the relevant lock. Regenerate with `uv pip compile pyproject.toml --python-version 3.11` and the relevant `--extra` flags. Locks pin exact transitive versions; platform-specific Linux Torch/CUDA wheels can differ from the tested macOS install. No conflicting app-store/PyABSA/no-deps workaround remains. Removed packages were legacy collector/model stack dependencies or unused environment tooling, not active API requirements. The opt-in safe joint extractor is now pinned and CPU-executed; domain ABSA quality remains unvalidated.

```bash
python3.11 -m venv .venv
source .venv/bin/activate
pip install -r requirements-test.lock
pip install -e . -c requirements-test.lock
pip check
make lint
make test
brand-pipeline demo
brand-pipeline demo
brand-pipeline evaluate
brand-pipeline serve --host 127.0.0.1 --port 8000
curl -fsS http://127.0.0.1:8000/health/live
curl -fsS http://127.0.0.1:8000/health/ready
curl -fsS http://127.0.0.1:8000/v1/summary
```

For real inference: install worker lock, complete the [permissions checklist](readiness/source-permissions-checklist.md), provide a valid private manifest, separate live DB and approved source export. All default permissions remain pending. Environment overrides defaults; no implicit `.env` search or credential loading occurs.

```bash
MODE=live DB_PATH=runtime/live/mentions.db OUTPUT_DIR=runtime/live/reports \
DATA_RIGHTS_CONFIRMED=true PERMISSIONS_PATH=/absolute/private/permissions.json \
brand-pipeline run --input /absolute/path/to/approved-mentions.json --as-of 2026-12-04T00:00:00Z
```

Each import item must satisfy `Mention`: explicit source/detail/native ID, English language, text, publication timestamp with timezone, provenance, optional HTTPS reference and review-only rating. Synthetic inputs are prohibited in live mode. No credentials or external alerts are necessary for approved-export processing. For an authorized NewsAPI development run set `ENABLED_SOURCES=news`, `DATA_RIGHTS_CONFIRMED=true` and `NEWS_API_KEY` in the environment. Do not use the free developer plan for production. Reprocessing after model/config/input changes is automatic; `--rebuild` explicitly recomputes the active version.

## Storage maintenance

Never migrate the only copy. Commands below create new paths and preserve source content:

```bash
brand-pipeline backup --db data/brand_mentions.db --destination runtime/legacy-copy.db
brand-pipeline migrate --db runtime/legacy-copy.db
# Restore to a NEW location; original/failed files remain untouched.
brand-pipeline backup --db runtime/legacy-copy.db.pre-v2.bak --destination runtime/restored-legacy.db
```

Migration creates a non-overwriting backup, maps legacy IDs and preserves original tables. Invalid legacy timestamps, ratings or deleted text produce rejection receipts. Old predictions have unverifiable version/provenance and are not promoted. Verify `PRAGMA integrity_check` and `PRAGMA foreign_key_check` before switching paths. Repeated migration refuses to overwrite its backup. Writer locks are per database, conservative across brands; do not remove a lock file to bypass a live process. Kernel lock release handles process death; the next runner marks abandoned `running` rows failed.

## Deployment and refresh

`Dockerfile` runs as UID/GID 10001 and excludes historical DBs, raw labels, reports and secrets. It builds a synthetic snapshot and serves the API. `docker build -t brand-reputation:0.2.0rc1 .` and `docker run --rm -p 127.0.0.1:8000:8000 brand-reputation:0.2.0rc1` were exercised by hosted Docker CI (local Docker is unavailable). The development Dockerfile uses a mutable Python 3.11 tag; the reviewed release-bundle path below pins a verified digest.

Render configuration installs only the API lock, builds a synthetic snapshot, binds `0.0.0.0:$PORT`, disables automatic deployment and requires no secrets. Liveness is used for static-demo process health; `/health/ready` separately refuses stale/degraded content. This intentionally avoids restart loops when an immutable historical demo becomes old. Deployment preparation was requested; no public deployment was authorized or performed. Current [deployment](https://render.com/docs/deploys.md) and [health-check](https://render.com/docs/health-checks.md) references were read; runtime hosting behavior remains unverified here.

The weekly workflow preserves Sunday 06:00 UTC cadence but now only builds aggregate synthetic artifacts with 14-day retention. It does not update a serving filesystem, commit a database, send alerts or deploy. Live ingestion remains suspended until rights and source configuration are approved. A future owner-controlled release must validate the manifest, build a sanitized immutable snapshot, deploy it explicitly and smoke-test it. Keep the previous image/snapshot for rollback. A Render rollback is not a database restoration; treat database path selection and backup restoration separately. No paid services are provisioned.

## Failure runbook

| Symptom | Evidence / response |
| --- | --- |
| Missing credentials / API quota | Inspect `runs.metadata.source_status`; disabled/failed/limited states are explicit. Respect provider quotas. Retry only bounded transient errors; never evade access restrictions. |
| Model download / device failure | Use pinned revision, verify available cache/disk and chosen CPU device. No silent model/device swap. Preserve last-good snapshot. The failure is recorded in durable run status, including model initialization errors. |
| DB busy / concurrent run | `writer_busy`; wait for current owner, inspect process/run state. Never bypass a live lock. |
| Interrupted run | Next lock owner marks stale `running` records interrupted; committed snapshot survives. |
| Corrupt snapshot / missing DB | API readiness returns 503 without creating a DB. Restore verified backup to a new path, validate schema/integrity, then select that path. |
| Stale/degraded source | `/status` reports snapshot freshness and latest run status. Keep prior good snapshot; no new success claims or external alerts. |
| Report export failure | Authoritative JSON+HTML remain transactionally stored. Check write permissions; regenerate immutable exports. Export is derivative, not the serving source of truth. |
| Alert uncertainty | Default skip; explicit transport claims are per alert/channel. Failed channels can retry after bounded backoff, at most three attempts. A crash after provider acceptance but before local success can duplicate delivery after the five-minute claim lease: at-least-once semantics, no exactly-once claim. |

Structured stage/run logs contain IDs, counts, duration and error category; they omit source text and exception details. `/v1/metrics` provides coverage and descriptive monitoring; distribution variation or model-version change is not evidence of accuracy degradation. Logs are not a measured availability SLA.

## Historical cancelled runs

Connected GitHub job logs for November 1 and 15, 2026 show repeated Reddit HTTP 403 blocks, a one-hour NLP task timeout, one retry after 60 seconds, and cancellation roughly 90 minutes after job start. The raw-data commit step was skipped. Timing is consistent with the configured 90-minute workflow limit; the log does not independently identify the cancellation actor, OOM, or a manual action. Evidence: `docs/evidence/historical-workflow-investigation.json`. Source authorization, incremental inference and bounded retry design address observed problems; hosted branch CI passed; the replacement scheduled workflow still awaits an approved merge/default-branch execution.

Locks can also be regenerated together with `python -m scripts.lock_dependencies` (requires `uv` and package-network access). Linux compilation consumes `requirements-linux-cpu.in`, which pins the official CPython 3.11 x86_64 CPU wheel URL and published hash. Verify a new wheel/platform before updating that input. The initial index-only installation failed in actual hosted CI; the corrected lock installed and ran all real models on Linux. The optional bounded model-smoke workflow uses original synthetic inputs only and requires no secrets.

To prepare the actual sanitized serving artifact from a validated approved summary (no deployment):

```bash
brand-pipeline snapshot --summary runtime/demo/reports/RUN_ID/summary.json --destination runtime/public/snapshot.db
# For real data ONLY after owner rights approval, explicitly add --approved-live.
DB_PATH=runtime/public/snapshot.db brand-pipeline serve
```

This creates a new database containing run metadata and canonical aggregate JSON plus re-rendered HTML; raw mention/prediction tables are empty. It refuses overwrites, incomplete/corrupt denominators and unapproved live publication. The concrete refresh path is approved summary → aggregate-only snapshot → owner-approved image/build → manual deployment → liveness/readiness/data smoke → retain previous image/snapshot for rollback. No automatic source-data handoff, deployment or rights approval is implied.

## Next-stage verification and releases

The [readiness report](readiness/stage-report.md) supersedes earlier unverified Linux/model/ABSA statements above where new evidence is recorded. Use `requirements-worker-linux.lock` for Linux CPU; `python -m scripts.model_smoke --output runtime/fresh-smoke` downloads pinned real weights and exercises only authored synthetic data. Default CI/demo remain keyless and do not download models. Opt-in live extraction uses `ASPECTS_ENABLED=true`; safe loader and domain limitations are in the model card. Permission approval does not establish model validity.

[Immutable release preparation](readiness/deployment-candidate.md) now pins an actual base digest, creates an aggregate-only snapshot, and verifies file hashes. The hosted container workflow builds this candidate and exercises read-only filesystem serving, UID and mutation rejection. Public deployment and license remain owner decisions. Existing root Docker/Render examples still represent synthetic demo builds; use the hash-verified bundle path for a reviewed release candidate.
