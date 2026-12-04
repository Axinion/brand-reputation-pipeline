"""Independent overall classification and optional aspect extraction, with explicit failures."""

import math
from functools import lru_cache

from nlp.taxonomy import IGNORE_TERMS, TAXONOMY, map_to_taxonomy
from pipeline.contracts import LABELS, Prediction, stable_id
from scrapers.normalizer import NORMALIZATION_VERSION

DEMO_MODEL = "synthetic-lexicon-v1"


def inference_version(classifier, threshold, extractor=None):
    return stable_id(
        classifier.version,
        threshold,
        TAXONOMY,
        sorted(IGNORE_TERMS),
        NORMALIZATION_VERSION,
        getattr(extractor, "version", "injected-extractor" if extractor else "aspects-disabled"),
    )


def map_distilbert_label(label, score, neutral_threshold=0.75):
    """Binary scores below threshold abstain; they never establish semantic neutrality."""
    if label.upper() not in {"POSITIVE", "NEGATIVE"}:
        raise ValueError("invalid binary label")
    return label.upper() if score >= neutral_threshold else "ABSTAIN"


def make_scored_id(mention_id, aspect, model_version="legacy-unverified"):
    return stable_id("prediction-v2", mention_id, aspect, model_version)


class DemoClassifier:
    """Authored fixture stub. Not an ML model and never selected for live inference."""

    version = DEMO_MODEL

    def predict(self, items):
        import re

        results = []
        for item in items:
            words = set(re.findall(r"\w+", item["normalized_text"].casefold()))
            pos = bool(words & {"good", "excellent", "love", "great"})
            neg = bool(words & {"bad", "terrible", "hate", "broken"})
            label = "POSITIVE" if pos and not neg else "NEGATIVE" if neg and not pos else "NEUTRAL"
            p = {x: (0.8 if x == label else 0.1) for x in LABELS}
            results.append({"id": item["id"], "probabilities": p, "truncated": False})
        return results


class TransformerClassifier:
    def __init__(self, model_id, revision, device="cpu", max_tokens=256):
        if len(revision) != 40 or any(c not in "0123456789abcdef" for c in revision):
            raise ValueError("immutable 40-character model revision required")
        import torch
        from transformers import AutoModelForSequenceClassification, AutoTokenizer

        if (
            device == "mps"
            and not torch.backends.mps.is_available()
            or device == "cuda"
            and not torch.cuda.is_available()
        ):
            raise RuntimeError("requested_device_unavailable; choose cpu explicitly")
        self.device = device
        self.max_tokens = max_tokens
        self.tokenizer = AutoTokenizer.from_pretrained(
            model_id, revision=revision, trust_remote_code=False
        )
        self.model = (
            AutoModelForSequenceClassification.from_pretrained(
                model_id,
                revision=revision,
                trust_remote_code=False,
                use_safetensors=None,
                weights_only=True,
            )
            .to(device)
            .eval()
        )
        self.labels = [
            str(self.model.config.id2label[i]).upper() for i in range(self.model.config.num_labels)
        ]
        if set(self.labels) != set(LABELS) and set(self.labels) != {"NEGATIVE", "POSITIVE"}:
            raise ValueError("unsupported model label semantics")
        self.version = f"{model_id}@{revision}:tokens={max_tokens}:preprocess=v2"

    def predict(self, items):
        import torch

        texts = [x["normalized_text"] for x in items]
        tokenized = self.tokenizer(
            texts, padding=True, truncation=True, max_length=self.max_tokens, return_tensors="pt"
        )
        lengths = [len(self.tokenizer.encode(t, truncation=False)) for t in texts]
        with torch.inference_mode():
            scores = (
                self.model(**{k: v.to(self.device) for k, v in tokenized.items()})
                .logits.softmax(-1)
                .cpu()
                .tolist()
            )
        return [
            {
                "id": r["id"],
                "probabilities": dict(zip(self.labels, s)),
                "truncated": n > self.max_tokens,
            }
            for r, s, n in zip(items, scores, lengths, strict=True)
        ]


@lru_cache(maxsize=2)
def get_classifier(model_id, revision, device="cpu", max_tokens=256):
    return TransformerClassifier(model_id, revision, device, max_tokens)


def validate_aspects(row, result, version):
    if result.get("format") == "spans-v1":
        from nlp.aspects import AspectSpan

        if result.get("output_id") != stable_id(row["normalized_text"]):
            raise ValueError("aspect output order mismatch")
        spans = []
        seen = set()
        for raw in result["spans"]:
            span = AspectSpan.model_validate(raw)
            if row["normalized_text"][span.start : span.end] != span.term:
                raise ValueError("aspect span text mismatch")
            if (span.start, span.end) in seen:
                raise ValueError("duplicate aspect offsets")
            seen.add((span.start, span.end))
            spans.append(span.model_dump())
        return [dict(result, mention_id=row["id"], model_version=version, spans=spans)]
    terms, labels, confs = (result.get(k, []) for k in ("aspect", "sentiment", "confidence"))
    if not len(terms) == len(labels) == len(confs):
        raise ValueError("aspect_batch_cardinality")
    aspects = []
    for term, label, confidence in zip(terms, labels, confs, strict=True):
        label = label.upper()
        if (
            not term
            or label not in LABELS
            or not math.isfinite(confidence)
            or not 0 <= confidence <= 1
        ):
            raise ValueError("invalid_aspect_output")
        category = map_to_taxonomy(term)
        if category not in {"ignore", "other"}:
            aspects.append((row["id"], version, term, category, label, confidence))
    return list(dict.fromkeys(aspects))


def infer_mentions(rows, classifier, batch_size=16, threshold=0.0, extractor=None):
    if not 1 <= batch_size <= 128 or not 0 <= threshold <= 1:
        raise ValueError("invalid inference settings")
    predictions, aspects = [], []
    version = inference_version(classifier, threshold, extractor)
    for start in range(0, len(rows), batch_size):
        batch = rows[start : start + batch_size]
        try:
            outputs = classifier.predict(
                [{"id": r["id"], "normalized_text": r["normalized_text"]} for r in batch]
            )
            if len(outputs) != len(batch) or [o["id"] for o in outputs] != [r["id"] for r in batch]:
                raise ValueError("batch_cardinality_or_order")
        except Exception:
            predictions.extend(
                Prediction(
                    mention_id=r["id"],
                    model_version=version,
                    label="ERROR",
                    reason="batch_inference_failed",
                )
                for r in batch
            )
            continue
        for row, output in zip(batch, outputs, strict=True):
            try:
                p = dict(output["probabilities"])
                # Binary baseline has zero neutral probability, not a neutral decision.
                if set(p) == {"NEGATIVE", "POSITIVE"}:
                    p["NEUTRAL"] = 0.0
                label = max(p, key=p.get)
                reason = None
                if p[label] < threshold:
                    label, reason = "ABSTAIN", "below_development_threshold"
                prediction = Prediction(
                    mention_id=row["id"],
                    model_version=version,
                    label=label,
                    probabilities=p,
                    reason=reason,
                    truncated=output["truncated"],
                )
            except Exception:
                prediction = Prediction(
                    mention_id=row["id"],
                    model_version=version,
                    label="ERROR",
                    reason="invalid_model_output",
                )
            predictions.append(prediction)
        if extractor is not None:
            results = extractor([r["normalized_text"] for r in batch])
            if len(results) != len(batch):
                raise ValueError("aspect_batch_cardinality")
            for row, result in zip(batch, results, strict=True):
                aspects.extend(validate_aspects(row, result, version))
    return predictions, aspects


def run_sentiment_pipeline(db_path, brand_name, batch_size=16):
    """Compatibility entry point: use the unified live runner (explicit configuration required)."""
    from config import Settings
    from pipeline.runner import run

    return run(
        Settings.from_env(mode="live", brand=brand_name, db_path=db_path, batch_size=batch_size)
    )


def run_fallback_pipeline(*args, **kwargs):
    raise RuntimeError("overall inference is now independent; use brand-pipeline run")
