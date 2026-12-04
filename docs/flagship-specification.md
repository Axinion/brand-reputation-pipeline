# Brand Reputation Intelligence Pipeline — Flagship Upgrade Specification

Repository: https://github.com/Axinion/brand-reputation-pipeline
Baseline inspected: `main`, commit `b4a9ca1c5b81daf6044a4e41c28ccce0750d6512` (2026-11-29).
Objective: deliver a reproducible, scientifically defensible, secure, production-oriented NLP/MLOps portfolio project, without unnecessary infrastructure or paid services.

## 1. Audit evidence and limitations

Static inspection through GitHub on December 3, 2026; no local execution, deployment smoke test, database inspection or secret scan was performed. Recheck findings against the actual checkout before changes. No repository changes were made during this audit.

- Existing stack: Reddit/news/app-review ingestion, normalization, SQLite, PyABSA aspect extraction, SST-2 DistilBERT fallback, aggregation, trend detection, composite health score, Slack/email alerts, Groq reports, Jinja HTML, Prefect, FastAPI, Render and weekly GitHub Actions.
- No test suite, PR CI workflow, Dockerfile, package manifest or LICENSE was visible in the inspected tree.
- Weekly scheduled workflow: six successes and two cancellations among the eight returned runs, October 11–November 29. Latest successful run: https://github.com/Axinion/brand-reputation-pipeline/actions/runs/46277211470. Cancelled November 1 and 15. Success does not establish data completeness or model quality.
- `requirements.txt` is a large environment freeze; weekly CI filters out conflicting pins and installs app-store-scraper with `--no-deps`. `requirements-prod.txt` uses materially different versions and excludes ML/orchestration dependencies.
- `config.py` hardcodes Netflix despite workflow/deployment setting `BRAND_NAME`. `scrapers/normalizer.py` strips non-ASCII before Unicode normalization. `nlp/sentiment_engine.py` uses pretrained checkpoints; no demonstrated training pipeline in the tree. SST-2 is binary; low confidence is mapped to neutral. Existing fallback selects mentions with no scored rows, not necessarily mentions missing overall sentiment. A star-derived sentiment helper exists; inspect all call sites to exclude label leakage. Aspect IDs and fallback IDs use inconsistent constructions. Batch results are zipped without explicit length checks in inspected code.
- `nlp/evaluator.py` evaluates only scored overall Google Play records for automated ground truth; source-level evaluation maps scores as stars without restricting to validated review sources in the inspected function. Existing manual CSV may store historic predictions: inspect and regenerate them against frozen text and current model. Empty-set metrics and global warning suppression need correction.
- `api/main.py` exposes a background subprocess trigger and process-local status; verify authentication and concurrency behavior. Render installs serving-only requirements, which cannot be assumed to support pipeline execution.
- `reports/report_generator.py` uses offset seven rows for week-over-week comparison, averages daily rates without weighting, uses lifetime source counts alongside weekly data, substitutes 50/zero/current date when data is missing, and returns None without Groq credentials. These can misrepresent results.
- `analytics/aggregator.py` uses mean confidence per polarity; inspect whether the calculation represents sentiment strength rather than classifier certainty. `database.py` upserts by ID and logs alert attempts; verify failed-attempt deduplication, brand isolation and stale predictions.
- Public tree contains `data/brand_mentions.db`, `nlp/manual_labels.csv` and many generated HTML reports. Data rights, personal information, retention and model/data provenance have not been verified. Mock-data scripts exist; verify no synthetic records are mixed into live evaluation.

### Historical evaluation (committed `nlp/metrics.json`, not rerun)

| Metric | Google Play weak labels | Manual labels |
|---|---:|---:|
| N | 189 | 100 |
| Accuracy | 83.07% | 70% |
| Macro F1 | 0.4474 | 0.5416 |
| Positive support / F1 | 15 / 0.4348 | 37 / 0.7397 |
| Negative support / F1 | 173 / 0.9074 | 51 / 0.7850 |
| Neutral support / F1 | 1 / 0 | 12 / 0.10 |
| Retrospective majority-class accuracy | 91.53% | 51% |

High-confidence weak-label subset: 91.62% accuracy, 167/189 examples (88.36% coverage). Manual Reddit: 77.78%, n=81; news: 36.84%, n=19. These small/imbalanced samples do not establish generalization. Majority accuracy above is a descriptive reference calculated from evaluation-set labels, not a properly trained baseline. Fit majority class on training labels for new comparisons. Preserve historical metrics unchanged in an explicitly labeled archive. Do not claim fine-tuning, 50K+ training records, production SLA, or improved metrics without corresponding evidence. README's 748 clean records, 722 coverage denominator and historical percentages require dated provenance and consistent denominators.

## 2. Execution rules

- P0 = release blocker; P1 = required flagship enhancement; P2 = optional only after P0/P1 pass.
- Work in a dedicated branch; preserve current behavior via characterization tests; use incremental commits. Do not force-push, rewrite history, merge, deploy publicly, send alerts, expose credentials or delete existing data without explicit approval.
- Keep SQLite, Prefect and FastAPI unless a demonstrated requirement justifies replacement. CPU-first, free/local demo, no Kubernetes, Redis, Kafka, paid LLM requirement or frontend rewrite.
- Before editing: inspect git status, HEAD, existing instructions, every relevant source file, schema, workflow, dependency graph and current tests. Record baseline commands and failures. Do not overwrite unrelated user changes.
- Paths and interfaces below are proposed where absent; adapt to the existing architecture, document deviations, and avoid duplicated implementations.
- Run tests with synthetic or approved sanitized fixtures by default. Never make external API calls from ordinary tests. Do not fabricate human annotations, benchmark results, production traffic, screenshots, test passes or CI badges.

## 3. P0 — Data integrity, provenance and privacy

Files: `scrapers/*`, `database.py`, `config.py`, `run_week1.py`, `pipeline/prefect_flow.py`, `.gitignore`, `data/`, `nlp/manual_labels.csv`, `outputs/`.

- [ ] Introduce typed configuration (Pydantic settings or equivalent), explicit env precedence, validated brand profile, source IDs, keywords, language, timezone, source limits, database/output paths, model IDs/revisions and feature flags. Preserve Netflix defaults; reject incompatible brand/source settings. Remove hardcoded denominators and brand-specific logic from reusable functions.
- [ ] Define validated mention schema: brand, stable source identity, native ID, source/detail, URL or permissible reference, raw/normalized text, publication time, ingestion time, rating where valid, language, provenance, synthetic flag, normalization version. Keep engagement score separate from review stars. Record rejection reason and counts. Do not replace missing source timestamps with current time silently.
- [ ] Use UTC-aware timestamps; normalize Unicode without destroying meaningful non-English text, emoji, negation or sentiment punctuation. Explicitly filter unsupported languages or use compatible models. Test empty, HTML, Unicode, malformed timestamp and spam/deleted inputs. Do not normalize away rating or source provenance.
- [ ] Use brand/source/native-ID composite identity, versioned stable content fingerprint for near/exact dedup where appropriate, and database uniqueness constraints. Distinguish duplicates from legitimate identical text by different users. Add migration and backup/restore; preserve legacy IDs through mapping where necessary. Check cross-brand collisions and orphaned records.
- [ ] Separate raw, validated, rejected and scored stages; track ingested, accepted, duplicate, rejected, eligible, scored and failed counts by source/run; publish precise denominators. Never silently truncate or silently treat a failed source as empty successful ingestion.
- [ ] Add data manifest/data card: source access method, license/terms, collection window, language, selection bias, class distributions, label source, allowed redistribution and retention. Verify provider terms and use authorized APIs; do not evade restrictions. If access is unavailable, mark source disabled/degraded and use fixture data for demos.
- [ ] Review committed database, labels, report outputs and git history for secrets, personal information and redistribution rights. Do not export raw user content by default; replace future public artifacts with synthetic/sanitized aggregate-only releases. Stop scheduled raw DB commits once a replacement publication path works. Preserve old artifacts privately if authorized; flag historical removal/rotation for owner approval. No automatic history rewrite.
- [ ] Keep synthetic data in explicit demo/test mode with separate DB and metadata; exclude it from live metrics and research claims. Mock scripts must not populate production data by default.

Acceptance: schema constraints enforced; identical fixture run twice creates no duplicate logical records; invalid records rejected with reasons; two brands with identical native IDs remain isolated; no secrets/raw unapproved text in public output; source failure is visible; migration tested on a disposable copy.

## 4. P0 — Correct NLP inference and label semantics

Files: `nlp/sentiment_engine.py`, `nlp/taxonomy.py`, `database.py`.

- [ ] Separate mention-level sentiment from aspect extraction. Produce exactly one overall prediction or explicit abstention/error per eligible mention per model version, even when aspect extraction finds aspects. Retain multiple aspect terms without conflating category and term.
- [ ] Separate `NEUTRAL` (semantic label) from `ABSTAIN`/`UNKNOWN` (insufficient model confidence) and inference failure. A binary SST-2 model cannot directly predict neutral. Preserve current binary model as historical baseline; introduce a genuinely three-class pretrained model with verified license and revision. Do not claim domain fine-tuning unless performed and tracked.
- [ ] Never derive prediction/confidence from gold star ratings, manual labels or other evaluation targets. Audit `_derive_overall_from_row` and fallback exception paths. Add test: changing a star rating with unchanged text must not change text-only prediction.
- [ ] Store raw model outputs/probabilities when available, predicted label, confidence, abstention reason, model checkpoint/revision, preprocessing version, inference timestamp and run ID. Aspect-specific confidence must not be represented as overall confidence.
- [ ] Validate batch result cardinality, order, probability/label validity and aspect/sentiment/confidence list lengths. Handle individual failures without misassigning predictions. Configure max token length and truncation tracking. Explicit CPU/MPS/CUDA selection with documented fallback; log actual device and model.
- [ ] Replace fragile IDs with stable version-aware keys; ensure rerun after a model/taxonomy update does not retain obsolete aspects in active aggregates. Use transactionally consistent stage writes. Reprocess only new/changed inputs or changed model/config; provide explicit full rebuild command.
- [ ] Pin model revisions and document compatible environments. Lazy-load once, use batching and inference mode where supported; do not instantiate models on each request.

Acceptance: one overall record per eligible mention/model or explicit failure; label-independence test passes; batch mismatch fails clearly; idempotent inference; genuine neutral distinct from abstention; active aggregations use one declared model version.

## 5. P0/P1 — Scientifically defensible evaluation

Files: `nlp/evaluator.py`, `nlp/model_card.md`, `nlp/metrics.json`; add `evaluation/` or equivalent.

### P0: dataset and protocol

- [ ] Archive legacy metrics and write dataset/evaluation manifests with hashes, split IDs, model revisions, seed, thresholds and execution date. Evaluate on frozen inputs rather than mutable weekly DB.
- [ ] Separate weak star-label evaluation from human text-label evaluation; validate ratings are 1–5, only legitimate review sources, and report disagreement limitations. Never map Reddit votes/news scores to sentiment labels. Report full eligible population, missing predictions, scored coverage and abstentions.
- [ ] Review manual CSV for selection process, duplication, label definitions, provenance, redistribution rights and prediction columns. Generate current predictions from text; do not reuse stored predictions as new results. Blind annotation to model predictions, provide annotation guidelines for overall and aspect sentiment, mark ambiguous examples, and document disagreement/adjudication. No fabricated labels.
- [ ] Create disjoint train/development/test groups by duplicate cluster and native item; use chronological split for temporal generalization and source-held-out evaluation where feasible. Fit vocabulary, threshold/calibration and preprocessing statistics only on appropriate training/development data. Freeze test set; no tuning on test.
- [ ] Expand genuinely human-labeled evaluation across positive, negative and neutral and all source types. Proposed initial target 300–600 examples with approximately 50 per class and adequate source coverage where feasible; report actual counts/uncertainty, not guaranteed numbers. If human labels unavailable, supply annotation tooling and explicitly mark the stronger evaluation blocked. Do not use LLM pseudo-labels as gold.

### P0: baselines and metrics

- [ ] Implement train-majority baseline, TF-IDF + logistic regression (class weighting as development-tuned option), existing binary heuristic model, and pinned three-class transformer. Use identical held-out samples; report excluded/failed examples. If training data inadequate, state which supervised baselines are blocked rather than fitting on test.
- [ ] Report accuracy, macro/weighted F1, balanced accuracy, per-class precision/recall/F1/support, confusion matrix, source/language breakdown, model/label coverage and abstention rate. Handle empty/absent classes explicitly; return null where undefined, not fake zero. Include sample sizes and denominators.
- [ ] Report confidence calibration with reliability diagram, ECE (binning documented), Brier score and risk–coverage for suitable probability outputs. Do not compare incomparable confidence values across model heads. Select abstention threshold on development set. Report accepted-only quality alongside overall coverage and rejected examples.
- [ ] Add paired bootstrap confidence intervals (seeded, grouped by duplicate cluster where needed), appropriate paired comparisons and effect sizes. Report uncertainty and negative results; do not require statistical significance as a release condition.
- [ ] Evaluate aspect extraction and category mapping separately from overall sentiment: span/term matching protocol, category precision/recall/F1, joint aspect-sentiment F1; use real aspect annotations or flag blocked. Do not present overall classification as ABSA performance.
- [ ] Record error slices: neutral, mixed sentiment, sarcasm, negation, short text, long/truncated text, source shift and unsupported languages. Include sanitized examples and failure taxonomy.

### P1: model comparison and optimization

- [ ] Compare pretrained models by macro F1, coverage, CPU latency, throughput, memory and model size. Use fair preprocessing and identical test sets. Select a default using development-set criteria and document trade-offs. Fine-tuning is optional only with adequate separate labels/compute and demonstrable benefit.
- [ ] Provide one deterministic evaluation CLI with output JSON, per-example predictions (private if needed), CSV summary, plots, dataset/model manifests and generated model card. Save failures and experiment configuration. Separate actual results from placeholders.
- [ ] Establish regression thresholds from measured validation baseline, not arbitrary target accuracy. If a model does not beat simpler baselines, report that honestly and select the stronger candidate or document trade-off.

Acceptance: same frozen dataset and model/config yield repeatable metrics within documented tolerance; no target leakage; independent baseline results; honest neutral/source performance; human annotation dependencies clearly flagged; evaluation command fails clearly for invalid input.

## 6. P0 — Analytics and alert correctness

Files: `analytics/aggregator.py`, `analytics/health_score.py`, `analytics/trend_detector.py`, `analytics/alert_engine.py`, `database.py`.

- [ ] Define mention-level and aspect-level aggregation grains. Prevent multiple aspects inflating overall mention totals. Separate confidence from sentiment strength; use documented signed label scores or calibrated probability expectation, not confidence alone. Explicit neutral/abstention/missing handling.
- [ ] Compute weighted period rates from counts, not unweighted daily percentages. Define denominators and fixed UTC calendar intervals. Preserve date gaps rather than silently treating no data as neutral. Validate scores bounded and proportions sum appropriately.
- [ ] Define health-index formula, weights, normalization when aspects missing, smoothing, minimum sample support and limitations. Label the score a heuristic proxy, not validated business KPI. Return unavailable/stale status if evidence insufficient. Test sparse/zero/imbalanced data and source mix shifts.
- [ ] Trend detection must use only prior observations in baseline, enforce minimum sample/window, handle zero variance and missing days, and avoid look-ahead. Document whether windows are calendar days or observations. Test spikes, flat series, sparse histories and boundary dates. Review multiple testing and false alarms across aspects.
- [ ] Stable alert deduplication by brand/date/aspect/type/channel; persist attempts and distinguish pending/sent/failed/skipped. Only successful delivery counts as sent; retry failed channels with bounded backoff. Prevent concurrent duplicate dispatch with transaction/claim mechanism; document at-least-once semantics and provider uncertainty.
- [ ] Disable external alert delivery by default in demo/test, escape user content for Slack/email, validate destinations, redact secrets, and test mock transport. Document rate limits and alert severity rules.

Acceptance: known fixture yields hand-calculated analytics; missing data never creates fabricated health score; repeated run does not duplicate successful alerts; failed delivery is retryable; one failed channel does not mask another.

## 7. P0 — Reporting and factual grounding

Files: `reports/report_generator.py`, `reports/render_template.py`, `reports/chart_generator.py`, `reports/templates/weekly.html`.

- [ ] Use explicit `as_of`, calendar reporting window and previous equal-length window. Apply same time boundaries to counts, alerts, charts and narrative; label lifetime counts separately. Replace OFFSET 7 with date-based comparison. No-data fields must be null/unavailable, not 50/0/current date.
- [ ] Generate canonical typed report summary containing counts, metric values, timestamps, source freshness, model version, coverage, evidence IDs and run status. Use this as source of truth for charts, API, HTML and narrative.
- [ ] Implement deterministic template narrative when no LLM key, timeout, invalid output or provider failure. Demo works without Groq. Expose generation mode and failure reason; do not silently label fallback text as LLM output.
- [ ] Treat source text as untrusted data. Use delimited sanitized evidence; no tool execution or secret access from narrative. Prefer structured LLM output with schema validation and evidence references; verify numerical claims against summary and drop unsupported claims or fall back. Keep recommendations distinct from facts. Avoid sending unnecessary raw user data to providers.
- [ ] Ensure HTML escaping/autoescape; sanitize any Markdown-to-HTML rendering and avoid unsafe `safe` usage for model/source text. Test `<script>`, HTML attributes, malicious links and prompt injection. Charts handle empty sets and close figures; atomic writes prevent partial reports.
- [ ] Generate a single sanitized sample HTML report and screenshots from real fixture execution. Include report period, generated timestamp, provenance, freshness, limitations and coverage. Use accessible colors, labels and responsive layout; no UI framework rewrite.

Acceptance: offline report generation succeeds; API and HTML numbers match canonical summary; missing values remain unavailable; invalid LLM output falls back; injection payloads cannot execute in report; deterministic fixture outputs reproducible apart from documented timestamps.

## 8. P0 — Pipeline orchestration and storage reliability

Files: `pipeline/prefect_flow.py`, `run_week1.py`, `database.py`, all stage modules.

- [ ] Consolidate duplicate entry points into one documented CLI with `demo`, `run`, `evaluate`, `serve`, and migration/rebuild operations as appropriate. Keep backward-compatible wrappers where useful. Make all paths independent of current working directory.
- [ ] Prefect stages use explicit dependencies and typed outputs, stage-level timeout/retry only for transient errors, bounded backoff, and distinguish complete/degraded/failed. Do not retry deterministic validation failures endlessly. Inspect cache policy: include brand/source/config/window/model/input revision or disable caching for side-effecting writes; never reuse stale data due to time-only cache.
- [ ] Persist run ID, start/end, code/config/model version, stage counts, source status, durations, error codes and artifact paths. Use transactional writes, SQLite foreign keys, sensible indexes, busy timeout and appropriate WAL/backup semantics. Migration tested against existing schema; read-only API opens no accidental empty DB.
- [ ] Enforce one active writer per database/brand as appropriate with a durable lock; recover stale locks safely. Preserve last known-good snapshot and publish only validated artifacts atomically. Ensure pipeline failure cannot overwrite healthy snapshot.
- [ ] Define report/alert behavior when sources fail or data stale; mark degraded and avoid claims of successful full ingestion. Make reruns deterministic with a fixed as-of date and seed.
- [ ] Profile stages on fixture and approved data; eliminate repeated full-history inference and N+1 operations only where measured. Bound batches, memory, network calls and timeouts.

Acceptance: fresh demo works; same run twice produces stable logical state; simulated source/model/write failures yield truthful status; previous valid report remains available; concurrent runs cannot corrupt DB; restart recovers safely.

## 9. P0 — API security and serving architecture

Files: `api/main.py`, `render.yaml`, `Procfile`, `requirements-prod.txt`.

- [ ] Split read-only serving from pipeline execution. Public portfolio API must default to read-only; disable `/run` mutation endpoint unless explicitly configured. Do not execute heavyweight subprocess in public request worker. If retaining admin trigger, authenticate, authorize, rate-limit, persist job status, enforce singleton execution and return 202/job ID. Prefer scheduled workflow or dedicated worker instead of exposing admin trigger publicly.
- [ ] Replace process-local status with persisted snapshot/run metadata. Ensure API-only deployment does not import heavyweight NLP or require pipeline dependencies. Health/liveness endpoint independent of data; readiness checks expected schema and snapshot availability. Expose source/data freshness and degraded state without leaking secrets or internal paths.
- [ ] Typed Pydantic response schemas, stable endpoint contract, bounded pagination/limits/date ranges, validated brand names, parameterized SQL, proper HTTP status codes for missing/stale/invalid data. Avoid synchronous blocking I/O in async endpoints; use sync handlers/threadpool or async DB appropriately.
- [ ] Audit path traversal, subprocess arguments, HTML injection, public sensitive fields, exception leakage, CORS and security headers. Do not accept arbitrary file paths, shell commands or external URLs from clients. Keep secrets out of logs, API responses and OpenAPI examples. Use least-privilege read-only DB connection for public service.
- [ ] Add `/health/live`, `/health/ready` and versioned data endpoints or equivalent compatible routes; retain documented existing routes. Include request/run IDs and measured request latency. Test valid/invalid input, absent DB, empty data, stale data, auth and concurrent requests.
- [ ] Resolve deployment persistence: immutable sanitized snapshot built from approved artifacts or durable storage with explicit refresh strategy. Do not assume ephemeral Render filesystem persists. Document how scheduled data reaches serving instance, failure behavior and rollback. Avoid provisioning paid resources automatically.

Acceptance: public mutation unavailable by default; no ML dependencies required for read-only API; API tests pass against disposable fixtures; startup/readiness reflects real data status; deployed smoke test recorded only if executed with authorization.

## 10. P0 — Packaging, dependencies and local reproducibility

- [ ] Replace environment-wide freeze with explicit direct dependencies plus reproducible lock(s) for core/API, NLP worker and development/test extras. Keep one source of dependency truth; generate serving requirements from it if platform needs them. Resolve PyABSA/protobuf/app-store-scraper conflicts properly; remove unused numbers-parser and other irrelevant packages if confirmed unused. Avoid `--no-deps` hacks unless isolated and rigorously documented/tested.
- [ ] Verify Python 3.11 compatibility, CPU installation and supported OS/device combinations; pin models and dependency versions based on actual compatibility/security checks. Run dependency resolver and `pip check`; record exact versions. Do not arbitrarily upgrade everything.
- [ ] Introduce `pyproject.toml` or equivalent, consistent imports and installable CLI. Remove global `sys.path` manipulation where feasible, global warning suppression, duplicated dotenv loading and import-time side effects. Maintain minimal architecture rather than unnecessary package relocation.
- [ ] Add `.env.example` covering all settings with safe defaults; `.gitignore` for secrets, caches, runtime DB, reports and model files; `.dockerignore`; non-root CPU-friendly Docker image(s) with healthcheck and explicit entrypoints. Separate heavy NLP image/profile only if needed. Do not bake secrets or live user data into images.
- [ ] Add Makefile or documented commands for install, demo, test, lint, evaluate, serve and build. Keyless offline demo must not download weights; fixture/stub NLP explicitly labeled synthetic. Real local inference path separately documented with model download requirements.

Acceptance: fresh supported environment installs without manual edits or unresolved dependencies; `pip check` succeeds; offline demo + API smoke work; worker and serving environments independently verified; container runs as non-root.

## 11. P0 — Automated testing and continuous integration

Add `tests/unit/`, `tests/integration/`, `tests/fixtures/`, `.github/workflows/ci.yml` or equivalent.

| Test area | Mandatory cases |
|---|---|
| Configuration | Env overrides, invalid values, missing optional keys |
| Scrapers | Mock HTTP, rate limit, timeout, partial response, pagination, invalid payload |
| Normalization | Unicode, malformed text/timestamp, duplicates, rejected records |
| Database | Migrations, uniqueness, brand isolation, rollback, idempotency, read-only behavior |
| NLP | Model stub, batch mismatch, aspect/overall distinction, abstention, no rating leakage, stale-model replacement |
| Evaluation | Known confusion matrix, absent class, empty input, coverage, split leakage, calibration |
| Analytics | Hand-calculated scores, weighted percentages, missing dates, zero variance, no look-ahead |
| Alerts | Success/failure, channel dedup, retry, dry run |
| Reports | Offline fallback, numeric consistency, window boundaries, unsafe HTML |
| API | Contract, invalid inputs, no DB, stale state, disabled trigger/auth, concurrency |
| Pipeline | Full fixture run twice, simulated stage failure, last-good snapshot, no network |

- [ ] Add pytest, coverage, Ruff lint/format, focused type checking on contracts, dependency audit and secret scan. Start with existing baseline, fix critical defects rather than mass-format unrelated code. Aim for >=80% coverage of critical pure logic, not superficial line coverage; report exact scope. Critical integrity/security tests mandatory regardless of percentage.
- [ ] PR/push CI must run on clean checkout, with no secrets or model downloads. Install locked dependencies, lint, type-check selected modules, run tests and fixture demo, upload coverage/test logs. Add optional manual or scheduled real-model smoke job with explicit resources.
- [ ] Use least privilege (`contents: read` for test jobs), bounded timeouts, concurrency cancellation for obsolete PR runs, pinned/trusted action revisions and dependency caching keyed to lockfiles. Do not use untrusted PR code with repository secrets.
- [ ] Weekly workflow: concurrency guard, coherent dependencies, bounded retries, explicit source status, publish only sanitized valid artifacts, retain run summary and last-good snapshot. Prefer Actions artifacts/release/static deployment over committing mutable raw DB; define retention. Only publishing job has write permission if necessary. Preserve weekly cadence; investigate two historical cancellations from logs if available.
- [ ] Verify actual workflow outcomes after authorized push; if not pushed, provide local outputs and mark hosted CI unverified. Do not create a fake passing badge.

Acceptance: deterministic suite passes in clean environment; no network/secret dependencies in standard CI; critical tests fail when corresponding defects deliberately reintroduced; coverage report and logs available; weekly publication cannot silently publish corrupt output.

## 12. P1 — Observability and measurable performance

- [ ] Structured logs (run ID, stage, source, severity, duration, count, error category); avoid raw text/credentials. Use standard logging rather than broad print statements and warning suppression. Configure log level.
- [ ] Run manifest/metrics: source freshness, ingest success/rejection/dedup counts, inference coverage/abstentions/errors, stage latency, report mode, alert attempts, DB size, last successful run. Expose lightweight API metrics or structured JSON; Prometheus optional, not required.
- [ ] Build reproducible benchmark script for normalization/ingestion fixture, NLP batch sizes, aggregation and API serving. Measure wall time, throughput, peak memory and API p50/p95 on fixed workload; record hardware, model version, input size, warmup, repeats, concurrency and cold/warm distinction. Label synthetic vs real-model benchmarks. No fabricated SLA.
- [ ] Add quality/freshness monitoring, source/class distribution changes and model-version drift summaries; avoid calling drift detection evidence of real degradation without labeled outcomes. Provide runbook for API quota, model download failure, DB lock, corrupt snapshot and missing credentials.

Acceptance: measured baseline and after-change results with commands and raw outputs; documented bottlenecks; no unjustified performance claims; failures diagnosable from run metadata.

## 13. P1 — Flagship documentation and portfolio presentation

- [ ] Replace placeholder clone URL with actual repository; remove outdated week-based setup instructions or retain only as history. README first screen: problem, concrete capabilities, architecture diagram, screenshot/sample output, exact keyless quickstart and actual CI status.
- [ ] Explain ingest → normalize → store → aspect/overall NLP → analytics → alert/report → read-only API. Document trade-offs: SQLite vs external DB, Prefect, model choice, fallback, batch processing, confidence and heuristic health index. Add deployment/data refresh diagram and failure paths.
- [ ] Provide `docs/architecture.md`, `docs/data-card.md`, `docs/evaluation.md`, `docs/operations.md`, `docs/security.md` (or consolidated equivalents), updated model card and API examples with real fixture outputs. Add versioned changelog/release notes and dependency/model attribution. Owner selects code license; do not choose one silently. Code license does not grant rights to scraped content or model weights.
- [ ] Create before/after comparison with historical metric labels, fresh evaluation, baseline performance, limitations, runtime methodology and verified automation. Include a claim-to-evidence table: claim, metric/artifact, command, dataset/model revision, status. Correct resume-ready claims without editing external résumé automatically.
- [ ] Include representative sanitized report, sample API responses, architecture diagram, one-command demo, reproducibility commands and known limitations. Avoid fabricated customer impact, production traffic, fine-tuning or sample counts. Keep README concise and link detailed documentation.
- [ ] Publish a versioned release candidate only after P0/P1 acceptance and owner approval. Document manual external tasks (data rights, labels, secrets, deployment, branch protection) and their actual status.

Acceptance: reviewer can understand architecture and limitations in minutes, run demo without keys, inspect model evaluation and reproduce claims, identify original contribution, and distinguish demo from live service.

## 14. P2 — Conditional extensions (not required)

Only after release gates pass: domain fine-tuning using legitimate train/dev/test labels; second brand demonstration; persistent hosted dashboard; additional language support; alternative ABSA checkpoints; stronger alert evaluation with labeled events; PostgreSQL migration if measured SQLite bottlenecks justify it. Do not add agent frameworks, vector databases, Kubernetes, paid monitoring or a frontend rewrite simply for keywords.

## 15. Suggested execution order

| Stage | Scope | Gate |
|---|---|---|
| S0 | Audit, baseline, characterization tests | Evidence ledger and plan |
| S1 | Configuration, dependencies, data contracts, privacy | Clean install, migrations, safe fixtures |
| S2 | NLP correctness and evaluation | Leakage tests, baseline metrics, honest model card |
| S3 | Analytics, alerts, reports | Deterministic calculations and offline report |
| S4 | Orchestration, API/security, deployment | Durable status, read-only serving, full fixture flow |
| S5 | CI, performance, documentation | Test/benchmark evidence and release checklist |

Implement tests alongside every stage, not only S5. Human annotation and rights review can proceed in parallel; neither should block safe local engineering. Initial Phase 05 estimate of 33–48 hours covered a smaller improvement scope; this expanded specification is not a verified time estimate. Re-estimate after S0.

## 16. Final acceptance checklist

- [ ] All P0 requirements completed or explicitly documented as blocked with exact reason and owner action; unresolved P0 means not release-ready.
- [ ] All P1 requirements completed or owner-approved deferral; optional P2 not required.
- [ ] Clean install and dependency consistency verified.
- [ ] Keyless offline demo, repeat run, API smoke and report generation verified.
- [ ] Data provenance, redistribution and privacy reviewed; synthetic/live separation verified.
- [ ] No target leakage, correct neutral/abstention semantics, full population coverage reported.
- [ ] Baselines, frozen evaluation protocol, per-class metrics, uncertainty and limitations published from actual runs.
- [ ] Analytics/alerts/report numerical correctness tested; no fake defaults for missing data.
- [ ] Public write/admin endpoint disabled or protected; secrets and XSS controls tested.
- [ ] Unit/integration/end-to-end tests, lint, dependency checks and coverage results recorded.
- [ ] CI and weekly workflow behavior verified where execution access permits; otherwise status explicitly unverified.
- [ ] Benchmark results reproducible; no unsupported claims.
- [ ] README, architecture, data/model cards, operations guide and sample artifacts consistent with implementation.
- [ ] Owner reviews license, external deployment and any destructive/publishing action.

## 17. Required Codex completion report

Create `docs/flagship-upgrade-report.md` with:

1. Starting and ending commit/branch, working-tree status and architecture changes.
2. Requirement-to-file/test mapping with status: completed, partially completed, blocked, not applicable, or deferred with reason.
3. Exact commands run, exit codes, test counts, coverage scope, linter/dependency/security results.
4. Actual evaluation results, historical comparison, dataset/model provenance, limitations and missing annotations.
5. Actual benchmarks with hardware/configuration and raw artifact paths.
6. Migration, privacy and deployment considerations; manual owner actions and risks.
7. Exact demo, evaluation, test, API startup and rollback commands.
8. Release gate verdict: ready/not ready, with remaining blockers. Never call it production-ready merely because fixtures pass.

## 18. Evidence references

- Baseline: https://github.com/Axinion/brand-reputation-pipeline/tree/b4a9ca1c5b81daf6044a4e41c28ccce0750d6512
- Historical evaluation: https://github.com/Axinion/brand-reputation-pipeline/blob/main/nlp/metrics.json
- README: https://github.com/Axinion/brand-reputation-pipeline/blob/main/README.md
- Source findings: `nlp/evaluator.py`, `nlp/sentiment_engine.py`, `api/main.py`, `pipeline/prefect_flow.py`, `database.py`, `config.py`, `requirements.txt`, `requirements-prod.txt`, `render.yaml`, `reports/report_generator.py`, `scrapers/normalizer.py`, `.github/workflows/weekly_pipeline.yml` at inspected baseline.
- Workflow history: https://github.com/Axinion/brand-reputation-pipeline/actions
