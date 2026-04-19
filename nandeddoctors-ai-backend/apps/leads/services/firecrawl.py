import os

import httpx
from django.conf import settings

from apps.leads.services.cache import cache_get, cache_set
from apps.leads.services.rate_limit import BUCKETS

FIRECRAWL_ENDPOINT = "https://api.firecrawl.dev/v1/scrape"


def _api_key() -> str:
    k = getattr(settings, "FIRECRAWL_API_KEY", None) or os.environ.get("FIRECRAWL_API_KEY")
    if not k:
        raise RuntimeError("FIRECRAWL_API_KEY not configured")
    return k


def firecrawl_scrape(url: str) -> str:
    hit = cache_get("firecrawl", url)
    if hit is not None:
        return hit.get("data", {}).get("markdown", "")
    BUCKETS["firecrawl"].wait()
    resp = httpx.post(
        FIRECRAWL_ENDPOINT,
        headers={"Authorization": f"Bearer {_api_key()}", "Content-Type": "application/json"},
        json={"url": url, "formats": ["markdown"]},
        timeout=60,
    )
    resp.raise_for_status()
    payload = resp.json()
    cache_set("firecrawl", url, payload)
    return payload.get("data", {}).get("markdown", "")
