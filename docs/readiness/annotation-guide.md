# Independent annotation and evaluation protocol

**Status: workflow implemented; zero approved real-data packets and zero new human annotations.** Historical predictions/ratings are excluded from new packets. Synthetic fixtures exercise the software only.

Obtain `annotate` permission for an exact private export first. Input JSON has `records` with `id`, `source`, declared `language: en`, `text`, optional timestamp and explicit non-synthetic provenance. Review language, source completeness, duplicates/syndication and privacy manually. Plan representative source/date coverage before sampling; do not balance by model predictions. Default cap is 100 items per source; this is a sampling cap, not a validated statistical power target. Recruit two independent humans and a separate adjudicator; retain their consent and private pseudonym mapping.

```bash
python -m evaluation.annotation_workflow create \
  --input /absolute/private/annotation-input.json \
  --permissions /absolute/private/permissions.json \
  --output runtime/private/packet --per-source 100
```

Give each annotator only their own CSV. Keep frozen input/manifest/splits private from annotators. Do not expose ratings, historic labels, model outputs, confidence or the other annotator's decisions. Split membership is assigned before annotation by exact normalized-text clusters (60/20/20, seed 42); it is not a temporal-generalization study and does not solve near-duplicate leakage.

Use `NEGATIVE`, `NEUTRAL`, `POSITIVE` for overall semantic sentiment. Neutral means no expressed positive/negative preference, not uncertainty. Mark `ambiguous` YES/NO; leave a rationale for mixed/unclear cases instead of guessing. Record the annotator pseudonym. Complete aspect spans as JSON arrays with `start`, `end`, `category`, `label` (Python character offsets into the frozen normalized text; end exclusive). Categories: price, quality, support, ux, delivery, other. The `label` is NEGATIVE/NEUTRAL/POSITIVE. `[]` means reviewed and no aspects; blank means not annotated. Keep distinct mentions of the same term as separate spans. Include negation/context when judging polarity, but mark only the aspect term itself.

Record reviewed error slices in `error_slices_json`: a JSON array from neutral, mixed, sarcasm, negation, short, long, truncated, unsupported_language, source_shift. `[]` means reviewed with none; blank means unreviewed. `ux` corresponds to usability. The keyword category mapper is heuristic and needs independent category gold.

```bash
python -m evaluation.annotation_workflow compare --packet runtime/private/packet \
  --a /absolute/private/completed-a.csv --b /absolute/private/completed-b.csv \
  --output runtime/private/disagreement-review
# Humans complete adjudication.csv; decisions INCLUDE or EXCLUDE require rationale.
python -m evaluation.annotation_workflow freeze --packet runtime/private/packet \
  --a /absolute/private/completed-a.csv --b /absolute/private/completed-b.csv \
  --adjudication runtime/private/disagreement-review/adjudication.csv \
  --output runtime/private/gold.json
```

Comparison reports actual raw agreement and Cohen's kappa (null when undefined). Aspect, ambiguity and slice conflicts also require review. EXCLUDE supports unresolved ambiguity without inventing neutral labels. Exclusions preserve original splits and retain provenance; a now-empty split fails rather than silently reshuffling. Import rejects changed text/metadata, invalid offsets, missing labels, overlapping annotator identities and adjudicators reusing either annotator identity. Frozen provenance retains the original dataset hash and permission attestation. Preserve file hashes and freeze artifacts without publishing source text.

After provenance review and separate exact-file `infer` permission for gold, score development rows only:

```bash
python -m evaluation.calibration score-dev --dataset runtime/private/gold.json \
  --permissions /absolute/private/gold-permissions.json \
  --output runtime/private/dev-predictions.json
python -m evaluation.calibration fit --predictions runtime/private/dev-predictions.json \
  --output runtime/private/calibration.json --min-coverage 0.90 --min-class-support 20
```

The coverage/support numbers above are an example owner-selected protocol, not a validated policy. Set them before examining results and justify sample size. Temperature and threshold fit only dev probabilities and require all three classes with minimum support. The tool never changes live configuration. Lock model/calibration/config, then run the untouched test once with full-population coverage, abstention/error counts, confusion/per-class metrics, grouped uncertainty, source/slice analysis and aspect term/category/joint metrics. If test results guide changes, obtain a new holdout; do not reuse it as development data. Current model choice and operational thresholds remain unvalidated.

For a safe software exercise use `evaluation/fixture.json` with explicit `--synthetic-demo` at creation/scoring, and a fresh output directory. Keep every resulting dataset/result marked synthetic; do not describe simulated CSV completions in tests as human labels.
