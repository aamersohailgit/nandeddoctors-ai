import httpx
import pytest
import respx

from apps.leads.services.exa import exa_search


@pytest.mark.django_db
@respx.mock
def test_exa_search_parses_results(settings):
    settings.EXA_API_KEY = "k"
    respx.post("https://api.exa.ai/search").mock(
        return_value=httpx.Response(200, json={"results": [{"title": "T", "url": "u"}]})
    )
    assert exa_search("ophthalmologist Nanded email")[0]["url"] == "u"
