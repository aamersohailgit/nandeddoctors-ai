import httpx
import pytest
import respx

from apps.leads.services.firecrawl import firecrawl_scrape


@pytest.mark.django_db
@respx.mock
def test_firecrawl_returns_markdown(settings):
    settings.FIRECRAWL_API_KEY = "k"
    respx.post("https://api.firecrawl.dev/v1/scrape").mock(
        return_value=httpx.Response(200, json={"data": {"markdown": "# Dr A\nPhone 999"}})
    )
    md = firecrawl_scrape("https://clinic.example")
    assert "Dr A" in md
