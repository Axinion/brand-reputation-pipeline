"""Unicode preserving normalization; validation records rejection reasons upstream."""

import html
import re
import unicodedata
from html.parser import HTMLParser

NORMALIZATION_VERSION = "unicode-nfkc-v2"


class _Text(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []
        self.hidden = 0

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style"}:
            self.hidden += 1
        self.parts.append(" ")

    def handle_endtag(self, tag):
        if tag in {"script", "style"}:
            self.hidden = max(0, self.hidden - 1)
        self.parts.append(" ")

    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(data)


def clean_text(text):
    if not isinstance(text, str):
        return ""
    parser = _Text()
    parser.feed(html.unescape(text))
    text = unicodedata.normalize("NFKC", "".join(parser.parts))
    text = "".join(c for c in text if not unicodedata.category(c).startswith("C") or c in "\n\t")
    return re.sub(r"\s+", " ", text).strip()


def is_useful(text, min_length=3):
    return len(clean_text(text)) >= min_length and clean_text(text).lower().strip("[] ") not in {
        "deleted",
        "removed",
        "edit",
    }


def normalize_mentions(mentions):
    return [
        dict(m, normalized_text=clean_text(m.get("text")))
        for m in mentions
        if is_useful(m.get("text"))
    ]
