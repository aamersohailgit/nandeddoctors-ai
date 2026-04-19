"""Thin helper over the ScrapeCache model — upsert, TTL-aware get."""
import hashlib
from datetime import timedelta
from typing import Any

from django.utils import timezone

from apps.leads.models import ScrapeCache

DEFAULT_TTL_SECONDS = 86400  # 24h


def _key(provider: str, url_or_query: str) -> str:
    return hashlib.sha256(f"{provider}:{url_or_query}".encode()).hexdigest()


def cache_get(provider: str, url_or_query: str) -> Any | None:
    key = _key(provider, url_or_query)
    try:
        row = ScrapeCache.objects.get(cache_key=key)
    except ScrapeCache.DoesNotExist:
        return None
    age = timezone.now() - row.fetched_at
    if age > timedelta(seconds=row.ttl_seconds):
        return None
    return row.payload_json


def cache_set(
    provider: str, url_or_query: str, payload: Any, *, ttl_seconds: int = DEFAULT_TTL_SECONDS,
) -> None:
    key = _key(provider, url_or_query)
    ScrapeCache.objects.update_or_create(
        cache_key=key,
        defaults={
            "provider": provider,
            "payload_json": payload,
            "fetched_at": timezone.now(),
            "ttl_seconds": ttl_seconds,
        },
    )
