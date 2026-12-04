# Architecture and contracts

The active system uses the existing module boundaries: scrapers, normalization, SQLite, NLP, analytics, reports, Prefect wrapper and FastAPI. All execution enters `pipeline.cli` → `pipeline.runner`; `run_week1.py` is a compatibility wrapper. Old Python functions that implied unauthorized collection now fail explicitly. The old API paths remain, but `/health-score` returns the canonical version-2 summary; clients requiring the old shape need adaptation. `/run` is removed.

## Data and inference

`Mention` validates source identity, explicit timestamps, language, rating provenance and synthetic mode. NFKC normalization preserves Unicode, emoji, negation and punctuation. HTML script/style text is discarded. Only declared English inputs are accepted; this is **not automatic language identification**. Owners of imported data must validate language independently. NewsAPI requests English explicitly.

Identity is SHA-256 over a JSON tuple of version, casefolded brand, source, source detail and native ID. A normalized-content fingerprint flags changes and groups exact duplicates; it does not collapse identical posts by different authors. Near-duplicate clustering beyond exact normalization remains an evaluation limitation. Legacy IDs are mapped without guessing lost native IDs.

Private raw text and normalized text live in validated mention rows. Rejected raw payloads are not retained: hashed/reference-only receipts preserve counts without collecting more personal content. Source collection is a bounded in-memory raw stage, validation produces typed records, inference produces separate overall and aspect rows. Missing source timestamps never become ingestion timestamps.

Overall prediction is independent of aspects and review ratings. Each eligible input receives a valid prediction, abstention or error. The model/config version hashes checkpoint identity, threshold, taxonomy, normalization and extractor version. Predictions from old versions remain archived; active joins declare exactly one version and fingerprint. Changes invalidate outdated predictions/aspects. Batches use ordered IDs and strict cardinality/probability checks. Model objects load lazily once per process. CPU is default; unavailable explicitly requested accelerators fail instead of silently switching hardware.

The optional pinned joint extractor loads standard Transformers code from verified safetensors with remote code disabled. It returns offset-preserving BIO spans with per-token probabilities and independent sentiment, not overall labels. Unknown polarity and truncated trailing spans are separate UNKNOWN/ABSTAIN states; neither becomes neutral. The legacy tuple extractor interface remains supported. Additive `aspect_inference` and `aspect_spans` tables preserve model-versioned processed/empty outcomes, repeated terms at distinct offsets and raw probabilities. Category aggregation averages known-polarity terms per mention/category; unknown/abstained/unmapped spans are excluded. Category mapping is heuristic. The report exposes aspect coverage and unvalidated quality. Default extraction stays disabled; `ASPECTS_ENABLED=true` is an explicit live-worker opt-in. No independent aspect gold or domain accuracy exists yet.

Live processing now checks the private permission manifest before collection/model initialization: explicit confirmation, approved and currently valid scopes, plus exact SHA-256 for imports. A Boolean alone cannot enable collection. Permission evidence records owner attestations; software cannot grant legal rights. All default sources remain pending. Annotation creation strips predictions/ratings, freezes exact-text-cluster splits, requires two blinded annotators and adjudication, and supports exclusion of unresolved ambiguity. Calibration only fits development probabilities and never auto-applies a threshold.

## Storage and publication

SQLite is adequate for this local, single-writer workload. Foreign keys, constraints, brand/date indexes, WAL and a 5-second busy timeout are enabled. `FileLock` uses an OS lock: only one pipeline owns a database, crashes release the kernel lock, and the next owner marks unfinished runs interrupted. Avoid placing the DB on a filesystem that does not support reliable SQLite/advisory locks.

A durable run row exists independently from its data transaction. Validated ingestion, predictions and publication commit together; injected failures roll them back and persist a failed run. Model initialization failures also leave a failed durable run row. Full rebuild is explicit; ordinary reruns select only missing/error/changed/version-mismatched inputs using bounded keyset batches. Inference holds the writer transaction, intentionally favoring atomicity over concurrent write availability; WAL readers remain available. This is a measured, modest-scale design, not a high-volume serving architecture.

`ReportSummary` is the source of truth for overall counts, periods, source freshness, aspects, daily observations, exploratory alerts, narrative and API responses. Report boundaries are UTC calendar `[as_of-7d, as_of)` and the prior equal window. Counts yield weighted rates; abstention/missing/error are separate. The heuristic index is 50×(1+mean signed label), with a minimum three scored examples. It is not classifier confidence or a validated business KPI. Aspect composite weights are normalized only across supported aspects. Smoothing requires three observed days inside seven calendar days; gaps are not neutral. Trends use prior dates only, minimum support and days; zero variance yields no finite sentiment z-score. Volume rules remain independent and multiple testing is not corrected.

Reports contain aggregate data only, autoescaped HTML, no unchecked Markdown and no external model/provider calls. A schema-validated optional evidence-selection helper cannot introduce provider prose or unchecked numeric facts. Recommendations and forecasts are not invented. Atomic DB publication stores JSON and HTML together. Files are immutable per-run exports via atomic rename. A failed/degraded replacement does not overwrite an existing good snapshot; run status remains visible separately. No source text enters the public API.

## Execution and serving

Prefect is an optional wrapper over the same runner, with side-effect caching disabled and no blanket deterministic retries. HTTP retries are bounded and limited to rate limits, timeouts and transient server errors. This avoids separate business logic and duplicated persistence. The wrapper currently has one task around transactional stages, not eight independently schedulable tasks; this is an explicit simplification and a remaining specification deviation.

```mermaid
flowchart TB
  W[Weekly Actions: synthetic fixture] --> A[Aggregate HTML + JSON artifact, 14-day retention]
  O[Owner approves future data publication] -.-> P[Sanitized immutable snapshot build]
  P -.-> S[API image / authorized manual Render deploy]
  A -. no automatic handoff .-> S
  R[Runner failure or degraded data] --> K[Retain last-good snapshot + persist failed/degraded run]
  S --> L[Liveness: process healthy]
  S --> Q[Readiness: schema + snapshot + freshness]
```

Serving installs no ML stack, opens DB read-only, and runs sync database endpoints in FastAPI's threadpool. No subprocess/admin trigger is exposed. Configuration-only Render and Docker examples build a synthetic snapshot; ephemeral serving storage is never assumed to receive future workflow files. Live refresh and rollback remain explicit owner-controlled releases. `snapshot` creates an aggregate-only SQLite serving artifact from validated canonical JSON, re-renders HTML safely, and requires explicit rights approval for live-mode input; no raw mention/prediction rows are copied.

## Immutable release preparation

`prepare-release` copies a selected source/lock allowlist and aggregate-only synthetic snapshot into a new directory, pins the official Python image digest, and hashes each file. `verify-release` rejects path traversal, unexpected/tampered files and raw rows. The UID 10001 image supports a read-only root filesystem. This is a concrete reviewed artifact path; it does not authorize or execute public deployment. See [release candidate](readiness/deployment-candidate.md).
