# Data card and provenance review

Review date: December 4, 2026 (America/Chicago). No data rights are inferred from public accessibility.

| Dataset | Collection / label source | Rights and use | Distribution / bias |
| --- | --- | --- | --- |
| `pipeline/fixtures/demo.json` | 12 original authored synthetic examples, December 1–2, 2026 | Software demonstration only; no third-party source content | English; 4 labels per class from a deterministic text stub; no ML claim |
| `evaluation/fixture.json` | 21 original authored synthetic examples (12 train / 3 dev / 6 test) | Software regression fixture; not human annotations | Simple short phrases, intentionally unrepresentative |
| Historical SQLite | 12,231 records at baseline; Reddit, NewsAPI, Google Play plus at least 400 synthetic IDs | Personal content and redistribution rights unverified; not served, exported or newly published | Historical weekly accumulation; source sampling, language and exact original native IDs incomplete |
| Historical manual CSV | 100 rows; 51 negative / 37 positive / 12 neutral, includes historic predictions | Annotation identity, blinding, adjudication and content rights unverified | 81 rows reference `mock_` records; unsuitable as claimed independent human gold |
| Private frozen exploratory subset | 19 non-mock news rows; exact text hashes and duplicate grouping; 11 train / 4 dev / 4 test | Local exploratory execution only; not authorization for redistribution | 18 exact-normalization clusters; no Reddit source coverage; underpowered, selection-biased |

Raw historical content has been preserved untouched, not approved for publication. The finite reachable-history credential scan found no matching credentials across 227 blobs at that scan; this is not a privacy clearance. Free text can contain identifying details even when simple email patterns find none. No automatic history rewrite, deletion or credential rotation was performed.

## Sources and permissions

- [Reddit Data API terms](https://redditinc.com/policies/data-api-terms): reviewed as a source-access dependency. The old unauthenticated JSON collection path is disabled. Owner must obtain approved API access and assess permitted retention/model processing and redistribution. No evasion fallback is provided.
- [NewsAPI terms](https://newsapi.org/terms): reviewed directly. Developer access is limited to development/testing; third-party copyright and restrictions on public disclosures remain applicable. No free production right is assumed. The authorized API adapter is opt-in and defaults disabled without credentials or rights confirmation. It logs explicit failure/limits rather than an empty success.
- Google Play / App Store: legacy third-party scraping libraries removed from active installation; rights and access are unresolved. Owner-approved exports may be imported with source identity, explicit rating provenance and language. No new live review collection was performed.

## Retention and public artifacts

New demo DBs and reports are under ignored `runtime/demo`, separate from `runtime/live`. Live synthetic records and synthetic evaluation items are rejected. Public sample artifacts contain only original fixture aggregates; no user quotations or source URLs. Weekly artifact retention is 14 days and no mutable raw DB commits occur. Private operational retention should be set by the owner to the shortest provider-permitted interval (proposed maximum 30 days pending provider review). Automatic deletion is intentionally not enabled without approval; old data remains a blocker until the owner decides private preservation and permitted removal.

The migration creates `.pre-v2.bak`, preserves all original tables/IDs, maps accepted legacy records, and rejects invalid records without inventing timestamps. Legacy predictions are not promoted into current scores or snapshots. Native-ID recovery, original collection permissions, automatic language validation, and near-duplicate/syndication review cannot be reconstructed from hashes alone.

Before any real data publication: approve per-provider rights, review content/PII, choose retention/deletion handling, establish source completeness windows and sign off the release manifest. Code licensing does not license source text or model weights.

A separate private review-star experiment freezes 300 newest valid Google Play items from 7,186 eligible rows; 180 train / 60 dev / 60 test. Test class supports are 14 negative, 6 neutral and 40 positive. Labels come exclusively from review stars (1–2 negative, 3 neutral, 4–5 positive), not independent text annotations. Model/scored-row availability is not a selection criterion. Weak-label and human-label reports remain separate. The resulting per-example data stays under ignored `runtime/evaluation`; only aggregate evaluation evidence is included here pending owner publication review.

## Owner follow-up

The owner confirmed no approved access and requested a permissions checklist. All sources, including approved_export, remain pending in `pipeline/source_permissions.json`; runtime checks now require a current scoped record and exact export hash. [Checklist](readiness/source-permissions-checklist.md). Two-annotator packets, disagreement/adjudication, frozen cluster splits and development-only calibration are implemented, but no real packet or independent labels have been created. Synthetic software tests do not change dataset provenance. Code license remains undecided by owner instruction.
