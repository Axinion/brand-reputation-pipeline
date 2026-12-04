"""Authorized NewsAPI adapter with bounded retries and explicit partial failures."""

import os
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

import requests


@dataclass
class SourceResult:
    status: str
    records: list[dict] = field(default_factory=list)
    error_code: str | None = None
    pages: int = 0
    limited: bool = False


def fetch_news(brand, as_of, limit=100, api_key=None, session=None, sleep=time.sleep):
    if not 1 <= limit <= 1000:
        raise ValueError("source limit outside [1,1000]")
    api_key = api_key or os.getenv("NEWS_API_KEY")
    if not api_key:
        return SourceResult("disabled", error_code="missing_credentials")
    session = session or requests.Session()
    end = datetime.fromisoformat(as_of.replace("Z", "+00:00"))
    if end.tzinfo is None:
        raise ValueError("timezone required")
    result = SourceResult("complete")
    seen = set()
    for page in range(1, 11):
        params = {
            "q": brand,
            "language": "en",
            "sortBy": "publishedAt",
            "pageSize": min(100, limit),
            "from": (end - timedelta(days=7)).isoformat(),
            "to": end.isoformat(),
            "page": page,
        }
        payload = None
        for attempt in range(3):
            try:
                response = session.get(
                    "https://newsapi.org/v2/everything",
                    params=params,
                    headers={"X-Api-Key": api_key},
                    timeout=(5, 20),
                )
                if response.status_code == 429 or response.status_code >= 500:
                    if attempt < 2:
                        sleep(min(2**attempt, 4))
                        continue
                    return SourceResult(
                        "failed", result.records, "rate_limit_or_transient", result.pages
                    )
                if response.status_code != 200:
                    return SourceResult(
                        "failed", result.records, "provider_access_denied", result.pages
                    )
                payload = response.json()
                break
            except (requests.RequestException, ValueError):
                if attempt < 2:
                    sleep(min(2**attempt, 4))
                    continue
                return SourceResult("failed", result.records, "network_or_json_error", result.pages)
        if (
            not isinstance(payload, dict)
            or payload.get("status") != "ok"
            or not isinstance(payload.get("articles"), list)
            or not isinstance(payload.get("totalResults"), int)
        ):
            return SourceResult("failed", result.records, "invalid_payload", result.pages)
        result.pages = page
        articles = payload["articles"]
        for a in articles:
            if not isinstance(a, dict):
                return SourceResult("failed", result.records, "invalid_article", page)
            url = a.get("url")
            if not url or url in seen:
                continue
            seen.add(url)
            result.records.append(
                {
                    "source": "news",
                    "source_detail": "newsapi",
                    "native_id": url,
                    "text": " ".join(str(a.get(k) or "") for k in ("title", "description")),
                    "timestamp": a.get("publishedAt"),
                    "url": url,
                    "language": "en",
                    "provenance": "NewsAPI authorized API; publisher: "
                    + str((a.get("source") or {}).get("name", "unknown"))
                    + "; source article rights require owner review",
                    "synthetic": False,
                }
            )
            if len(result.records) >= limit:
                result.limited = payload["totalResults"] > len(result.records)
                return result
        if not articles or page * min(100, limit) >= payload["totalResults"]:
            return result
    result.limited = True
    return result


def scrape_news(brand_name, days_back=7, max_articles=100):
    if days_back != 7:
        raise ValueError("use fetch_news with an explicit reporting window")
    result = fetch_news(brand_name, datetime.now(timezone.utc).isoformat(), max_articles)
    if result.status != "complete":
        raise RuntimeError(result.error_code)
    return result.records
