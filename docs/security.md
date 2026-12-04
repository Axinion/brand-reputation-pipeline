# Security and privacy review

## Trust boundaries and controls

The public API has no write, model execution or arbitrary-path/URL endpoint. It opens the configured database with SQLite URI `mode=ro` and `query_only`, parameterizes SQL, validates bounded inputs and returns typed summaries. Request IDs and measured server latency accompany responses; exception responses omit paths and details. Synchronous endpoints use the FastAPI threadpool. CORS is not opened. CSP blocks scripts, framing, external content, forms and base-URL changes; no raw text or credentials are returned. FastAPI's optional `/docs` UI may be constrained by the strict CSP; `/openapi.json` remains the contract.

HTML uses Jinja autoescape, contains no model `safe` filter and never renders untrusted Markdown links. Source/provider text is not injected into reports or sent to external LLMs. An optional helper accepts only schema-validated evidence identifiers and still renders canonical numeric text. There is no tools/secrets access from a narrative model. HTML injection, malformed input, absent/corrupt/stale data, concurrent reads and disabled mutations are exercised with disposable fixtures.

External alert delivery is disabled. Explicit transport injection is available for owner-authorized integrations and mocked tests, using channel-specific transactional claims and bounded attempts. Slack text uses `plain_text`; email content is escaped. No built-in provider destination is accepted from API clients. Default scheduled work has no secrets and read-only repository permissions. Untrusted PR code receives no repository secrets. Action revisions are pinned; package installation follows generated locks. Public deployment/merge/push/history rewriting are owner actions and were not performed.

## Models and dependencies

Checkpoint IDs and immutable revisions are in `nlp/model_registry.json`. `trust_remote_code=False`; modern Torch restricted `weights_only=True` loading is explicit. Safetensors is preferred where available; official Cardiff weights at the selected revision are supplied as `.bin`. No arbitrary user model URL is exposed through the API. Model assets remain a supply-chain risk even when a library flag is set; keep hashes/revisions, verify upstream license, update advisory scans, and process only owner-trusted artifacts.

Initial dependency audit found vulnerabilities in filelock 3.32.7 and Transformers 4.57.6. Targeted bounds and locks now resolve filelock 4.2.1+ and Transformers 5.10+; the exact tested environment is recorded separately. Repeated advisory audit found no known vulnerabilities in the installed worker environment at execution time. This is a dated advisory result, not proof of absence of vulnerabilities.

The working-tree detector uses offline verification, with narrow allowlists for public checkpoint commits and dummy test credentials. Lock/evidence/history/raw-content exclusions are documented, not silently represented as fully scanned. A separate finite-pattern scan inspected all reachable Git blobs and searched historical content for credential formats; it did not print matches. No matching credentials were found at that scan. Basic email-pattern review did not certify historical content safe. Do not publish raw artifacts pending manual privacy/rights review; free text and URLs can still identify people. See `docs/evidence/history-security.json` for exact scope.

## Remaining owner security actions

Approve source access, redistribution and retention; review historical content and decide private preservation/removal without an automatic history rewrite. Rotate any credentials identified by subsequent provider/history review. Choose a code license independently from data/model rights. Enable branch protection and required hosted checks after authorized push. Verify container runtime/non-root enforcement on a Docker-enabled host and deploy smoke tests only after approval. Configure log retention and access controls before using real private data. No security claim depends on secrets merely being absent in the demo.
