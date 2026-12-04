# Changelog

## 0.2.0rc1 — local candidate, December 4, 2026

Added typed configuration/data/prediction/report contracts; Unicode-preserving normalization; composite identities; backed-up nondestructive migration; isolated fixtures; versioned text-only inference; frozen evaluation, baselines, calibration, grouped uncertainty and annotation tooling; count-weighted analytics and prior-only trends; durable channel claims; escaped deterministic reporting; transactional last-good snapshots; read-only API; locked environments, CI, non-root Docker configuration; measured benchmarks and evidence ledger.

Security changes: removed unauthenticated execution endpoint; disabled unapproved source collectors; stopped weekly raw-data commits; removed conflicting scraper dependency hacks; updated dependencies after actual advisory findings. API v2 canonical summary changes the old `/health-score` payload. Old entrypoint names remain where safe; unsafe legacy live behavior fails explicitly. Existing data, historical metrics and Git history are preserved.

This candidate is **not released or production-ready**. Human/data rights, reproducible real ABSA, representative evaluation, hosted CI and deployment/runtime verification remain explicit release gates.
