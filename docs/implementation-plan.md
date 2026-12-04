# Flagship upgrade plan and baseline

Acceptance contract: supplied flagship specification, all sections read before changes.
Starting commit: b4a9ca1c5b81daf6044a4e41c28ccce0750d6512. Branch: codex/flagship-upgrade.
No local instructions or existing tests. Clean initial checkout. Python 3.11 available; baseline `python3.11 -m pytest` failed (pytest absent).

## Dependency order

1. **P0 S0** inspect every module, schema, dependencies, workflows and historical artifacts; preserve historic metrics; characterize defects.
2. **P0 S1** typed settings, Unicode validation, composite identities, transactional versioned SQLite migration, backup and explicit demo separation; install minimal API/test environment.
3. **P0 S2** separate overall/aspect inference; versioned predictions, cardinality and probability validation, no rating leakage; frozen evaluation protocol, baselines, uncertainty/calibration and annotation tooling.
4. **P0 S3** count-weighted analytics, prior-only trends, channel-specific durable alert claims, canonical report summary, escaped keyless reports.
5. **P0 S4** single CLI, durable runs and writer lock, last-good publication, read-only API, dependency and deployment separation.
6. **P0/P1 S5** CI, full fixture tests, measured benchmarks, security review, professional documentation and granular acceptance ledger.
7. **P2** deferred until gates pass; no infrastructure expansion.

Tests run at each stage. No push, public deployment, alerts, destructive data cleanup or license selection authorized.

## Independently verified baseline

SQLite integrity_check: ok; 12,231 raw rows, 11,695 scored rows, 120 daily rows, 31 health scores, 13 alerts, 884 delivery log rows. 400 raw IDs begin `mock_`: synthetic/live contamination confirmed. Manual CSV contains 100 labels (51 negative, 37 positive, 12 neutral), historical prediction/confidence columns and no annotation provenance. No conclusion about human labeling quality or rights is warranted.

Static findings confirmed: hardcoded brand; ASCII loss; missing timestamps replaced by now in review helper; score-derived helper exists but has **no callers** (potential leakage helper, not proven runtime leakage); aspect/overall conflation; unchecked zip truncation; all-history inference; low confidence becomes neutral; evaluation reuses historic manual predictions and maps nonreview scores; confidence-weighted analytics; current observation in trend baseline; channel dedup suppresses failed second channel; time-offset reports and invented defaults; missing-key report failure; unauthenticated subprocess; writable API DB; raw DB weekly commits; conflicting environment freeze.

Existing PyABSA checkpoint is an unpinned alias. Preserve historical results; do not represent it as a reproducible validated model. Runtime of legacy heavy stack cannot be inferred from weekly success. External rights, annotation expansion, real model comparison, hosted CI, Docker runtime and deployment each require their own evidence.
