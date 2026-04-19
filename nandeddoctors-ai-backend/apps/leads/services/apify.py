"""Apify actor runner: POST run, poll status, pull items. Results cached by input hash."""
import json
import os
import time
from typing import Any

import httpx
from django.conf import settings

from apps.leads.services.cache import cache_get, cache_set
from apps.leads.services.rate_limit import BUCKETS

APIFY_BASE = "https://api.apify.com/v2"
POLL_INTERVAL_SEC = 5.0
POLL_TIMEOUT_SEC = 30 * 60  # 30 minutes


def _token() -> str:
    k = getattr(settings, "APIFY_KEY", None) or os.environ.get("APIFY_KEY")
    if not k:
        raise RuntimeError("APIFY_KEY not configured")
    return k


def run_apify_actor(actor_id: str, run_input: dict[str, Any]) -> list[dict[str, Any]]:
    cache_q = f"{actor_id}:{json.dumps(run_input, sort_keys=True)}"
    hit = cache_get("apify", cache_q)
    if hit is not None:
        return hit

    BUCKETS["apify"].wait()
    start = httpx.post(
        f"{APIFY_BASE}/acts/{actor_id}/runs",
        params={"token": _token()},
        json=run_input,
        timeout=60,
    )
    start.raise_for_status()
    run_id = start.json()["data"]["id"]

    deadline = time.monotonic() + POLL_TIMEOUT_SEC
    dataset_id: str | None = None
    while time.monotonic() < deadline:
        r = httpx.get(
            f"{APIFY_BASE}/actor-runs/{run_id}", params={"token": _token()}, timeout=30,
        )
        r.raise_for_status()
        d = r.json()["data"]
        if d["status"] == "SUCCEEDED":
            dataset_id = d["defaultDatasetId"]
            break
        if d["status"] in ("FAILED", "ABORTED", "TIMED-OUT"):
            raise RuntimeError(f"Apify run {run_id} ended: {d['status']}")
        time.sleep(POLL_INTERVAL_SEC)

    if dataset_id is None:
        raise TimeoutError(f"Apify run {run_id} did not complete within timeout")

    items_r = httpx.get(
        f"{APIFY_BASE}/datasets/{dataset_id}/items", params={"token": _token()}, timeout=60,
    )
    items_r.raise_for_status()
    items = items_r.json()
    cache_set("apify", cache_q, items)
    return items
