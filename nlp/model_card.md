# Model card — version 0.2.0rc1

No model was trained or domain-fine-tuned in this project. Predictions use pretrained checkpoints; synthetic demo classification is an authored software stub.

| Candidate | Immutable revision | License / intended use |
| --- | --- | --- |
| `cardiffnlp/twitter-roberta-base-sentiment-latest` | `3216a57f2a0d9c45a2e6c20157c20c49fb4bf9c7` | CC BY 4.0, English three-class sentiment, trained on Twitter/TweetEval upstream |
| `distilbert/distilbert-base-uncased-finetuned-sst-2-english` | `714eb0fa89d2f80546fda750413ed43d93601a13` | Apache 2.0, English binary SST-2 baseline |
| Synthetic lexicon v1 | Repository code | Software demo only; no measured NLP validity |

Upstream [Cardiff model card](https://huggingface.co/cardiffnlp/twitter-roberta-base-sentiment-latest) defines negative/neutral/positive and its training domain. [DistilBERT model card](https://huggingface.co/distilbert/distilbert-base-uncased-finetuned-sst-2-english) describes the binary classifier. Model registry metadata was retrieved directly and immutable weights ran locally on CPU. Weights remain outside the repository. This repository's missing code license is not a model-weight license.

All eligible mentions receive a separate overall prediction, abstention or explicit error. Aspects never substitute for overall labels; ratings/annotations are not passed into inference. Labels, full probabilities, truncation, preprocessing/inference/model version and run IDs are stored. Unknown confidence is not semantic neutral. Default threshold zero makes no selective-calibration claim. Explicit unavailable MPS/CUDA fails; verified hardware is CPU on macOS arm64, Python 3.11.11.

Fresh local comparison uses 19 non-mock legacy news items, split 11/4/4. Label provenance and blinding remain unverified; only four test items means no strong model ranking. Majority, TF-IDF/logistic and three-class RoBERTa each initially measured 25% accuracy. Binary corrected baseline uses abstention and reports coverage separately; the historical neutral heuristic is also reproduced as a named comparator. Exact results, per-class support, confusion matrices, source/language/slice breakdowns, ECE/Brier, grouped uncertainty and execution manifests are in `docs/evidence/legacy-exploratory-evaluation.json`. Historic results are preserved unchanged under `docs/history`, not represented as rerun or improvement.

Default RoBERTa is a semantic-capability choice; it has not demonstrated domain superiority. CPU timing/parameter sizes appear in `docs/evidence/model-benchmark.json` on 24 identical synthetic inputs; warm throughput is not a production SLA. Historical manual metrics included 81 mock-linked examples. Better independent labels, source coverage, neutral/mixed/sarcastic annotations and data rights are release blockers. No ABSA accuracy is available: a reproducibly pinned extraction artifact and independent aspect gold are still needed. The optional extractor contract and exact term/category/joint metric implementation are tested with synthetic examples.

Failure risks: source/domain shift; sarcasm/negation; genuinely mixed sentiment; context beyond token truncation; selection/class imbalance; unvalidated language declaration; uncalibrated confidence; source freshness and collection gaps. Health index and alerts are descriptive heuristics, not business outcomes. Do not use these outputs for consequential decisions without validation and human review.

A separate executed review-star test (60 reviews, selected newest-300 subset from 7,186 eligible rows) measured RoBERTa accuracy 81.67% and macro F1 0.6724, TF-IDF/logistic 78.33% and 0.5218, and train-majority 66.67% and 0.2667. Supports are 14 negative / 6 neutral / 40 positive. These are weak star-agreement metrics, not human text accuracy or a comparison on the historical 189-item population. See `docs/evidence/weak-review-evaluation.json` and the expanded protocol in `docs/evaluation.md`.
