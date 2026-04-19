import httpx
import pytest
import respx

from apps.leads.services.tavily import tavily_search


@pytest.mark.django_db
@respx.mock
def test_tavily_search_returns_parsed_results(settings):
    settings.TAVILY_API_KEY = "test-key"
    route = respx.post("https://api.tavily.com/search").mock(
        return_value=httpx.Response(200, json={
            "results": [{"title": "Dr A", "url": "https://ex.com", "content": "..."}]
        })
    )
    out = tavily_search("dermatologist in Nanded", max_results=5)
    assert route.called
    assert out[0]["title"] == "Dr A"


@pytest.mark.django_db
@respx.mock
def test_tavily_search_uses_cache_on_second_call(settings):
    settings.TAVILY_API_KEY = "test-key"
    route = respx.post("https://api.tavily.com/search").mock(
        return_value=httpx.Response(200, json={"results": [{"title": "X"}]})
    )
    tavily_search("q", max_results=3)
    tavily_search("q", max_results=3)
    assert route.call_count == 1
