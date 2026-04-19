from datetime import timedelta

import pytest
from django.utils import timezone

from apps.leads.models import ScrapeCache
from apps.leads.services.cache import cache_get, cache_set


@pytest.mark.django_db
def test_set_then_get_hit():
    cache_set("tavily", "doctors in nanded", {"results": [1, 2, 3]})
    assert cache_get("tavily", "doctors in nanded") == {"results": [1, 2, 3]}


@pytest.mark.django_db
def test_get_miss_returns_none():
    assert cache_get("tavily", "never stored") is None


@pytest.mark.django_db
def test_expired_entry_returns_none():
    cache_set("exa", "q", {"v": 1}, ttl_seconds=10)
    row = ScrapeCache.objects.get()
    row.fetched_at = timezone.now() - timedelta(seconds=60)
    row.save()
    assert cache_get("exa", "q") is None


@pytest.mark.django_db
def test_set_is_idempotent_upsert():
    cache_set("tavily", "q", {"v": 1})
    cache_set("tavily", "q", {"v": 2})
    assert cache_get("tavily", "q") == {"v": 2}
    assert ScrapeCache.objects.count() == 1
