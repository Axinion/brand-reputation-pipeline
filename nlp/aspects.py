"""Pinned safetensors-only joint aspect span/polarity extraction; no remote code."""

import hashlib
import json
import math
import re
from functools import lru_cache
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, model_validator

from nlp.taxonomy import map_to_taxonomy
from pipeline.contracts import stable_id

REGISTRY = Path(__file__).with_name("aspect_registry.json")
SENTIMENTS = {"NEGATIVE", "NEUTRAL", "POSITIVE", "UNKNOWN"}


class AspectSpan(BaseModel):
    model_config = ConfigDict(extra="forbid")
    start: int = Field(ge=0)
    end: int = Field(gt=0)
    term: str = Field(min_length=1)
    label: str
    category: str
    confidence: float = Field(ge=0, le=1)
    reason: str | None = None
    token_probabilities: list[dict[str, float]] = Field(default_factory=list)

    @model_validator(mode="after")
    def valid(self):
        if (
            self.end <= self.start
            or not math.isfinite(self.confidence)
            or self.label not in SENTIMENTS | {"ABSTAIN"}
        ):
            raise ValueError("invalid aspect span")
        if self.label in {"UNKNOWN", "ABSTAIN"} and not self.reason:
            raise ValueError("aspect reason required")
        for probabilities in self.token_probabilities:
            if (
                any(not math.isfinite(p) or not 0 <= p <= 1 for p in probabilities.values())
                or abs(sum(probabilities.values()) - 1) > 1e-5
            ):
                raise ValueError("invalid token probabilities")
        return self


def decode_spans(text, offsets, labels, probabilities, truncated=False):
    """Strict BIO boundaries, original normalized-text offsets, no unknown→neutral mapping."""
    if not len(offsets) == len(labels) == len(probabilities):
        raise ValueError("token output cardinality mismatch")
    spans = []
    active = []
    previous_end = 0

    def flush():
        if not active:
            return
        start = active[0][0]
        end = active[-1][1]
        sentiment = active[0][2]
        while start < end and text[start].isspace():
            start += 1
        while end > start and text[end - 1].isspace():
            end -= 1
        if start == end:
            active.clear()
            return
        term = text[start:end]
        scores = [p[label] for _, _, _, label, p in active]
        reason = "model_unknown_polarity" if sentiment == "UNKNOWN" else None
        spans.append(
            AspectSpan(
                start=start,
                end=end,
                term=term,
                label=sentiment,
                category=map_to_taxonomy(term),
                confidence=sum(scores) / len(scores),
                reason=reason,
                token_probabilities=[p for *_, p in active],
            ).model_dump()
        )
        active.clear()

    for (start, end), label, p in zip(offsets, labels, probabilities, strict=True):
        if start == end == 0:
            flush()
            continue
        if not 0 <= start < end <= len(text) or start < previous_end:
            raise ValueError("invalid token offsets")
        previous_end = end
        if (
            label not in p
            or any(not math.isfinite(value) or not 0 <= value <= 1 for value in p.values())
            or abs(sum(p.values()) - 1) > 1e-5
        ):
            raise ValueError("invalid token probabilities")
        if label == "O":
            flush()
            continue
        match = re.fullmatch(r"([BI])-ASP-(Negative|Neutral|Positive|Unknown)", label)
        if not match:
            raise ValueError("unexpected aspect label schema")
        prefix, sentiment = match[1], match[2].upper()
        if (
            label not in p
            or any(not math.isfinite(v) or not 0 <= v <= 1 for v in p.values())
            or abs(sum(p.values()) - 1) > 1e-5
        ):
            raise ValueError("invalid token probabilities")
        if (
            prefix == "B"
            or active
            and (active[0][2] != sentiment or text[active[-1][1] : start].strip())
        ):
            flush()
        # An orphan I begins a span deterministically; the transition policy is deterministic.
        active.append((start, end, sentiment, label, p))
    flush()
    if truncated and spans:
        last_end = max((end for start, end in offsets if end > start), default=0)
        if spans[-1]["end"] == last_end:
            spans[-1]["label"] = "ABSTAIN"
            spans[-1]["reason"] = "span_touches_truncation_boundary"
    return spans


class SafeAspectExtractor:
    def __init__(self, device="cpu", max_tokens=256):
        if not 8 <= max_tokens <= 512:
            raise ValueError("invalid aspect token limit")
        import torch
        from huggingface_hub import hf_hub_download
        from transformers import AutoModelForTokenClassification, AutoTokenizer

        meta = json.loads(REGISTRY.read_text())
        revision = meta["revision"]
        if not re.fullmatch("[a-f0-9]{40}", revision) or meta["license"] != "mit":
            raise ValueError("unapproved aspect registry")
        if device not in {"cpu", "cuda", "mps"}:
            raise ValueError("invalid device")
        if (
            device == "cuda"
            and not torch.cuda.is_available()
            or device == "mps"
            and not torch.backends.mps.is_available()
        ):
            raise RuntimeError("requested aspect device unavailable")
        path = hf_hub_download(meta["model_id"], "model.safetensors", revision=revision)
        digest = hashlib.sha256()
        with open(path, "rb") as f:
            for block in iter(lambda: f.read(1024 * 1024), b""):
                digest.update(block)
        expected = meta["files"]["model.safetensors"]["lfs"]["sha256"]
        if digest.hexdigest() != expected:
            raise ValueError("aspect weight checksum mismatch")
        self.tokenizer = AutoTokenizer.from_pretrained(
            meta["model_id"], revision=revision, trust_remote_code=False, use_fast=True
        )
        if not self.tokenizer.is_fast:
            raise ValueError("offset-capable fast tokenizer required")
        self.model, info = AutoModelForTokenClassification.from_pretrained(
            meta["model_id"],
            revision=revision,
            trust_remote_code=False,
            use_safetensors=True,
            weights_only=True,
            output_loading_info=True,
        )
        if info.get("missing_keys") or info.get("mismatched_keys"):
            raise ValueError("incomplete aspect checkpoint")
        self.model = self.model.to(device).eval()
        self.device = device
        self.max_tokens = max_tokens
        self.labels = [self.model.config.id2label[i] for i in range(self.model.config.num_labels)]
        allowed = {"O"} | {
            f"{prefix}-ASP-{sentiment}"
            for prefix in ("B", "I")
            for sentiment in ("Negative", "Neutral", "Positive", "Unknown")
        }
        if set(self.labels) != allowed:
            raise ValueError("unexpected aspect model labels")
        self.version = f"{meta['model_id']}@{revision}:sha256={expected}:tokens={max_tokens}:bio=v1"
        self.weights_sha256 = expected

    def __call__(self, texts):
        import torch

        if not texts:
            return []
        encoded = self.tokenizer(
            texts,
            padding=True,
            truncation=True,
            max_length=self.max_tokens,
            return_offsets_mapping=True,
            return_special_tokens_mask=True,
            return_tensors="pt",
        )
        offsets = encoded.pop("offset_mapping").tolist()
        special = encoded.pop("special_tokens_mask").tolist()
        lengths = [len(self.tokenizer.encode(text, truncation=False)) for text in texts]
        with torch.inference_mode():
            scores = (
                self.model(**{k: v.to(self.device) for k, v in encoded.items()})
                .logits.softmax(-1)
                .cpu()
                .tolist()
            )
        if len(scores) != len(texts):
            raise ValueError("aspect batch cardinality mismatch")
        output = []
        for text, off, mask, values, length in zip(
            texts, offsets, special, scores, lengths, strict=True
        ):
            tokens = [{self.labels[i]: float(v) for i, v in enumerate(prob)} for prob in values]
            labels = [max(p, key=p.get) for p in tokens]
            off = [
                (0, 0) if hidden else tuple(position)
                for hidden, position in zip(mask, off, strict=True)
            ]
            truncated = length > self.max_tokens
            spans = decode_spans(text, off, labels, tokens, truncated)
            output.append(
                {
                    "format": "spans-v1",
                    "spans": spans,
                    "truncated": truncated,
                    "model_checkpoint": self.version,
                    "token_count": length,
                    "output_id": stable_id(text),
                }
            )
        return output


@lru_cache(maxsize=1)
def get_extractor(device="cpu", max_tokens=256):
    return SafeAspectExtractor(device, max_tokens)
