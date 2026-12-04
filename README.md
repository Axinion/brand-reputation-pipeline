# Brand Reputation Intelligence Pipeline

A local-first NLP engineering project for turning timestamped brand mentions into auditable sentiment summaries and a read-only API. Versioned predictions, explicit coverage, transactional SQLite snapshots, keyless reports, and reproducible evaluation make the evidence inspectable.

**Status: release gates remain open.** Local verification is recorded in [the upgrade report](docs/flagship-upgrade-report.md). [Linux CI and Docker smoke checks passed](https://github.com/Axinion/brand-reputation-pipeline/actions/runs/47369365445). Public deployment has not been performed. No production SLA or demonstrated business impact is claimed.

The upgrade lives on `codex/flagship-upgrade`. The commands below check out that branch. See [publication status](docs/publication-status.md) for hosted verification.

```bash
git clone --branch codex/flagship-upgrade https://github.com/Axinion/brand-reputation-pipeline.git
cd brand-reputation-pipeline
python3.11 -m venv .venv
source .venv/bin/activate
pip install -r requirements-test.lock
pip install -e . -c requirements-test.lock
brand-pipeline demo
brand-pipeline serve
# Open http://127.0.0.1:8000/report
```

Installation requires package-network access. After installation, `demo` works offline without keys or weight downloads. It uses 12 original synthetic mentions and an explicitly labeled deterministic classifier stub. **Synthetic results are software checks, not ML quality measurements.** The fixed demo period ends at December 3, 2026, 00:00 UTC; freshness will eventually expire and readiness will truthfully return 503.

![Actual report from the synthetic fixture](docs/samples/report.png)

[Open the sample report](docs/samples/report.html) · [Canonical sample JSON](docs/samples/summary.json)

```mermaid
flowchart LR
  A[Approved export / authorized API] --> B[Unicode validation + rejection receipts]
  F[Isolated synthetic fixture] --> B
  B --> C[SQLite: composite identities + private text]
  C --> D[Versioned overall prediction]
  C --> E[Optional independent aspect extractor]
  D --> G[Count-weighted analytics + prior-only trends]
  E --> G
  G --> H[Canonical summary + escaped deterministic HTML]
  H --> I[Atomic last-good snapshot]
  I --> J[Read-only FastAPI]
```

Original contributions: composite identity and migration contracts; rating-independent inference; frozen leakage-aware evaluation with full-population coverage and grouped uncertainty; canonical, aggregate-only reports; singleton writing and last-good snapshots; safe API and evidence-led release review. SQLite and optional Prefect are retained. No paid infrastructure is required for the demo.

| Command | Purpose |
| --- | --- |
| `make test` | Offline unit, integration and end-to-end verification |
| `make lint` | Ruff, formatting and focused type checking |
| `brand-pipeline demo` | Repeatable synthetic pipeline; safe to rerun |
| `brand-pipeline evaluate` | Frozen synthetic baseline comparison |
| `python -m scripts.benchmark` | Measured synthetic workload and in-process API latency |
| `brand-pipeline serve` | Loopback API; `/docs`, `/v1/summary`, `/status`, `/report` |
| `brand-pipeline migrate --db COPY.db` | Backed-up migration preserving legacy tables |

For real CPU models install `requirements-worker.lock`. See [evaluation](docs/evaluation.md), [model card](nlp/model_card.md), [architecture](docs/architecture.md), [data card](docs/data-card.md), [operations](docs/operations.md) and [security](docs/security.md).

**Actual exploratory ML result:** after excluding 81 synthetic historical annotations, only 19 legacy news examples remain (11 train / 4 development / 4 test). Train-majority, TF-IDF/logistic and RoBERTa each score 25% accuracy on those four test examples. This is not credible generalization evidence. Full per-class, coverage, calibration and uncertainty results are in [the executed artifact](docs/evidence/legacy-exploratory-evaluation.json). Historical metrics are preserved separately and must not be presented as current results.

[Next-stage readiness work](docs/readiness/stage-report.md) adds evidence-bound permission gates, blinded annotation/adjudication, development-only calibration, verified safetensors aspect extraction and immutable release preparation. Aspect extraction is opt-in and domain accuracy remains unvalidated.

Live Reddit/review adapters are disabled pending authorized access and rights review. NewsAPI is opt-in with a valid current owner permission record, explicit rights confirmation and credentials; its free developer plan is not a production hosting license. The weekly workflow now publishes synthetic aggregate artifacts, never raw databases. No source data, historical reports or Git history has been deleted.

The owner has left the code license undecided. See the [source permissions checklist](docs/readiness/source-permissions-checklist.md), [annotation protocol](docs/readiness/annotation-guide.md) and [deployment candidate](docs/readiness/deployment-candidate.md). Existing source content and model weights have separate rights; this repository does not confer those rights.
