# Source access and permissions checklist

Owner decision, December 4, 2026: **no approved source access yet**. All five entries in `pipeline/source_permissions.json` remain pending. This checklist records review work; it grants no rights. No collection was enabled.

| Source | Evidence the owner must obtain | Current access path |
| --- | --- | --- |
| News | Account/plan authorization for the intended environment; permission for content processing, retention and aggregate display; publisher restrictions | Official NewsAPI adapter, disabled by default |
| Reddit | Approved API access and permitted application/use; retention, deletion and model-processing conditions | Legacy unauthenticated adapter remains disabled |
| Google Play | Provider-authorized collection or an export the owner is entitled to process; review-content use and retention terms | Approved export only |
| App Store | Provider-authorized collection or an entitled export; review-content use and retention terms | Approved export only |
| Approved export | Dataset owner/provider identity, provenance, exact content hash and evidence covering inference/annotation separately | Hash-bound private JSON import |

For each source, the owner should record:

- [ ] Provider, application/account, intended purpose and access method.
- [ ] Current terms and any written permission, contract or plan restriction. Public availability and working scraper code do not establish permission.
- [ ] Separate scopes: `collect`, `infer`, `annotate`, `publish_aggregates`. Permission to read is not assumed to cover all four.
- [ ] Whether source text can be shown to independent annotators; who may access it and where.
- [ ] Allowed retention, deletion requests, privacy review, personal-content handling and redistribution limits. The manifest records retention days; it does not automatically delete existing data.
- [ ] Reviewer, UTC review date, expiry date, private evidence reference and review renewal process.
- [ ] For exports: SHA-256 of the exact input file. Derived gold/dev files need their own reviewed hashes before real inference.
- [ ] An independent check that proposed aggregate publication is permitted and does not expose personal information.

Keep evidence and credentials outside Git. Copy the pending manifest to a private location, replace placeholder references, and change only sources actually approved. An approved entry requires `reviewed_by`, `reviewed_at`, `expires_at`, `evidence_reference`, `retention_days`, nonempty `allowed_uses`, and (for `approved_export`) `dataset_sha256`. Dates must have explicit timezones. The runtime checks current validity, requested scopes and exact export hash before loading models or collecting data. `DATA_RIGHTS_CONFIRMED=true` alone is insufficient.

```bash
python -m pipeline.permissions --manifest /absolute/private/source-permissions.json
shasum -a 256 /absolute/private/approved-mentions.json
# Only after genuine owner approval and the matching private manifest:
MODE=live DATA_RIGHTS_CONFIRMED=true \
PERMISSIONS_PATH=/absolute/private/source-permissions.json \
DB_PATH=runtime/live/mentions.db OUTPUT_DIR=runtime/live/reports \
brand-pipeline run --input /absolute/private/approved-mentions.json --as-of 2026-12-04T00:00:00Z
```

A manifest is an attestation, not an automated legal review. It cannot establish whether a reviewer had authority. All source access still needs owner review. Existing historical content has not been newly cleared, deleted or republished.

Primary references: [NewsAPI terms](https://newsapi.org/terms), [Reddit Data API terms](https://redditinc.com/policies/data-api-terms), [Google Play terms](https://play.google.com/about/play-terms/), [Apple media-services terms](https://www.apple.com/legal/internet-services/itunes/). NewsAPI developer access must not be assumed to authorize production use. Google/Apple links are review starting points; the applicable API, account, jurisdiction and content terms still need owner verification.
