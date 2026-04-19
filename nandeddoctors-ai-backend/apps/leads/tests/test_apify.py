import httpx
import pytest
import respx

from apps.leads.services.apify import run_apify_actor


@pytest.mark.django_db
@respx.mock
def test_run_apify_actor_polls_and_returns_items(settings, monkeypatch):
    settings.APIFY_KEY = "k"
    monkeypatch.setattr("apps.leads.services.apify.POLL_INTERVAL_SEC", 0.01)

    respx.post("https://api.apify.com/v2/acts/actor/runs").mock(
        return_value=httpx.Response(201, json={"data": {"id": "run1"}})
    )
    respx.get("https://api.apify.com/v2/actor-runs/run1").mock(
        return_value=httpx.Response(200, json={
            "data": {"status": "SUCCEEDED", "defaultDatasetId": "ds1"}
        })
    )
    respx.get("https://api.apify.com/v2/datasets/ds1/items").mock(
        return_value=httpx.Response(200, json=[{"name": "Dr A"}, {"name": "Dr B"}])
    )

    items = run_apify_actor("actor", {"input": 1})
    assert len(items) == 2
