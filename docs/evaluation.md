# Evaluation protocol and executed results

## Reproduce

```bash
pip install -r requirements-worker.lock
pip install -e . -c requirements-worker.lock
brand-pipeline evaluate --output runtime/evaluation/fixture
python -m evaluation.prepare_legacy --output runtime/evaluation/legacy-frozen.json
brand-pipeline evaluate --dataset runtime/evaluation/legacy-frozen.json --output runtime/evaluation/legacy --transformers
python -m scripts.model_benchmark --output runtime/model-benchmark.json
```

First real-model execution downloads public pinned weights. The original content stays local; inference sends no evaluation text to a provider. For a cached offline rerun set `HF_HUB_OFFLINE=1`. The legacy preparation command is for local audit only; rights and annotation provenance remain unverified. Do not publish the resulting private dataset or per-example predictions.

`evaluate` validates disjoint native IDs, normalized-text/duplicate clusters and explicit train/dev/test membership. Vocabulary and logistic regression are fit on training data only; class weighting is chosen on development macro F1. Test labels are never used for fitting. Majority class comes from training, not the test-label majority. Frozen file SHA-256, split IDs, model revision, seed, settings and execution date are saved with metrics. A normalized-text chronological cluster split is used for the historical subset; its tiny size and missing original timestamps/collection design prevent a strong temporal or source-held-out generalization claim.

The primary metrics use the full labeled test population, including missing/error/abstention. Accepted-only accuracy is accompanied by coverage and abstention. Undefined precision/recall/F1 are null rather than fabricated zeros; macro F1 averages defined class F1s and explicitly lists each support. Confusion columns include all semantic labels, abstain, error and missing. ECE uses ten equal-width bins; multiclass Brier is the sum of squared class errors. Reliability and confidence-ranked risk/coverage are descriptive, not proof of calibration. Confidence ties in ranked risk/coverage retain deterministic input order. Grouped paired bootstrap (500 replicates, seed 42) reports accuracy and macro F1 deltas against train-majority. Such small intervals are not reliable evidence of population effects.

## Actual results

Historical metrics remain byte-preserved at `docs/history/metrics-baseline.json`. The old 83.07% weak-label and 70% manual accuracies were not reproduced on the old selected scored population; those results are not comparable to a new frozen split. The old manual evaluation includes 81 mock IDs, and its recorded predictions were not reused.

The fresh exploratory test contains **four non-mock news examples**, drawn from only 19 eligible legacy rows. Train/dev/test sizes: 11/4/4, 18 exact duplicate clusters total. The test has two negative, one neutral and one positive item. No independent annotation quality or content permission claim is made. See `docs/evidence/legacy-exploratory-evaluation.json` for exact current results including the separately named historical low-confidence-to-neutral heuristic and corrected abstaining binary baseline. On the initially executed corrected comparison, all models had 25% full-population accuracy; corrected binary coverage was 50%, other candidates 100%. Published artifacts are the authority if this summary differs after an executed rerun.

Synthetic evaluation: majority 33.33% accuracy / 0.1667 macro F1; TF-IDF/logistic and synthetic stub 100% / 1.0 on six test phrases. This tests plumbing, **not generalization**. Synthetic results are never pooled with live data. No 300–600-example human dataset exists. No ABSA quality result or domain fine-tuning is claimed.

## Model choice and confidence

Default real overall candidate is English Cardiff three-class RoBERTa because it has actual semantic neutral. This is a capability choice, not a demonstrated quality win. CPU benchmarking uses identical 24 short synthetic inputs, 256-token maximum, one warmup, three repeats, two Torch threads, batch sizes 1/8/16. Raw timings, model parameter bytes and isolated process peak RSS are published. Each candidate runs in a separate process; RSS includes interpreter and library memory as well as weights.

No calibrated abstention threshold is selected from four development examples. Default threshold 0 disables confidence selection. Binary 0.75 is explicitly a historical comparison setting. The separately reported old binary heuristic converts low confidence to neutral solely to reproduce its behavior; it is not used by live inference. Its heuristic-neutral outputs have no valid three-class probability calibration, so calibration is unavailable for that comparator. Any future operational threshold must be selected on an adequate separate development set and frozen before test access.

## Error analysis and annotation

Source, language and neutral/short/long/negation slices are computed from declared metadata. Mixed sentiment, sarcasm, unsupported language and source-shift slices require valid annotations/held-out sources; empty slices have null quality, not implied success. On four news examples, majority and three-class predictions miss three items; this is a source-shift warning, not statistical evidence of production degradation. Text examples are kept private pending redistribution rights. Representative **synthetic** failure taxonomy:

| Input | Failure mode to annotate |
| --- | --- |
| “Great, another broken update.” | sarcasm and mixed lexical polarity |
| “The price is bad but the picture is excellent.” | mixed overall sentiment; separate aspect labels |
| “Not good.” | negation, insufficient lexical stub semantics |
| Long repetitive complaint | token truncation and evidence beyond limit |

Prediction-blind annotation export: `python -m evaluation.annotation --input APPROVED.json --output runtime/annotations.csv --per-source 100`. It excludes synthetic records and omits historic model columns. Two annotators should independently label positive/negative/neutral or flag ambiguity, quote exact aspect terms/categories/polarities, and record disagreement/adjudication. Neutral means no evaluative polarity, not uncertainty. Freeze source-stratified, duplicate-grouped train/dev/test before tuning. Do not use LLM labels as gold. Review mixed/sarcastic/negated/long samples explicitly. `aspect_metrics` implements exact casefolded term, category and joint aspect-sentiment set F1 per mention; independent gold remains blocked.

## Fresh review-star experiment (separate weak labels)

`python -m evaluation.prepare_weak --output runtime/evaluation/weak-frozen.json --limit 300` freezes the newest 300 reviews from 7,186 eligible historical Google Play rows, independent of historic scores/predictions. Training/development/test: 180/60/60, grouped by normalized duplicate text. This is a selected recent subset, not full-population accuracy. Ratings are weak labels only and are never passed to classifiers. The local source rights and English declarations remain unverified. Test supports: negative 14, neutral 6, positive 40. Exact frozen hash, split IDs, labels, configuration and paired intervals are in `docs/evidence/weak-review-evaluation.json`; source selection denominators are in `docs/evidence/weak-dataset-population.json`.

| Model | Test N | Accuracy | Macro F1 | Scored coverage |
| --- | ---: | ---: | ---: | ---: |
| Train-majority | 60 | 66.67% | 0.2667 | 100% |
| TF-IDF + logistic | 60 | 78.33% | 0.5218 | 100% |
| Historical binary neutral heuristic | 60 | 81.67% | 0.6242 | 100% |
| Corrected binary with abstention | 60 | 80.00% | 0.5501 | 95% |
| Three-class RoBERTa | 60 | 81.67% | 0.6724 | 100% |

No model was fine-tuned and no test-based threshold optimization followed this run. These results are not comparable to historical 189-example metrics because selection, class balance and protocol differ. Star/text disagreement and six neutral examples severely limit interpretation. Accuracy gain against majority on this particular weak-label subset is not evidence of business impact or broad brand/source generalization. Human-gold threshold/calibration/regression gates remain open. The historical heuristic has no genuine neutral probability calibration and its calibration fields are null. Raw binary and three-class confidence values are not treated as interchangeable certainty measures.

## Independent annotation and dev-only calibration follow-up

The [annotation guide](readiness/annotation-guide.md) documents executable prediction-blind packets, two annotators, raw agreement/kappa, adjudication/exclusions, immutable cluster splits and structured aspect/slice gold. Inputs need exact-file annotation permission. No real annotations were manufactured. `evaluation.calibration` scores only dev rows and fits temperature/coverage thresholds with explicit support requirements; it does not apply a deployment threshold. Human-label model selection, independent aspect evaluation and operational calibration remain blocked by approved representative data and human work.
