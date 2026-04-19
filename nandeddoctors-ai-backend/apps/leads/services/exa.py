"""Exa neural-search client."""
import os
from typing import Any

import httpx
from django.conf import settings

from apps.leads.services.cache import cache_get, cache_set
from apps.leads.services.rate_limit import BUCKETS

EXA_ENDPOINT = "https://api.exa.ai/search"


def _api_key() -> str:
    key = getattr(settings, "EXA_API_KEY", None) or os.environ.get("EXA_API_KEY")
    if not key:
        raise RuntimeError("EXA_API_KEY not configured")
    return key


def exa_search(query: str, *, num_results: int = 10) -> list[dict[str, Any]]:
    cache_q = f"{query}|num={num_results}"
    hit = cache_get("exa", cache_q)
    if hit is not None:
        return hit.get("results", [])
    BUCKETS["exa"].wait()
    resp = httpx.post(
        EXA_ENDPOINT,
        headers={"x-api-key": _api_key(), "Content-Type": "application/json"},
        json={"query": query, "type": "neural", "numResults": num_results},
        timeout=30,
    )
    resp.raise_for_status()
    payload = resp.json()
    cache_set("exa", cache_q, payload)
    return payload.get("results", [])
