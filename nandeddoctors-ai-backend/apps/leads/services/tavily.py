"""Tavily web-search client with caching + rate limiting."""
import os
from typing import Any

import httpx
from django.conf import settings

from apps.leads.services.cache import cache_get, cache_set
from apps.leads.services.rate_limit import BUCKETS

TAVILY_ENDPOINT = "https://api.tavily.com/search"


def _api_key() -> str:
    key = getattr(settings, "TAVILY_API_KEY", None) or os.environ.get("TAVILY_API_KEY")
    if not key:
        raise RuntimeError("TAVILY_API_KEY not configured")
    return key


def tavily_search(query: str, *, max_results: int = 10) -> list[dict[str, Any]]:
    """Run a Tavily search; return list of {title, url, content} dicts."""
    cache_q = f"{query}|max={max_results}"
    hit = cache_get("tavily", cache_q)
    if hit is not None:
        return hit.get("results", [])

    BUCKETS["tavily"].wait()
    resp = httpx.post(
        TAVILY_ENDPOINT,
        json={
            "api_key": _api_key(),
            "query": query,
            "max_results": max_results,
            "search_depth": "basic",
        },
        timeout=30,
    )
    resp.raise_for_status()
    payload = resp.json()
    cache_set("tavily", cache_q, payload)
    return payload.get("results", [])
