# apps/leads/tests/test_presence_run.py
from io import StringIO
from unittest.mock import patch

import pytest
from django.core.management import call_command

from apps.leads.models import Lead, PresenceSignal


@pytest.mark.django_db
def test_presence_run_writes_signals_for_each_source():
    lead = Lead.objects.create(
        full_name="Dr X", normalized_name="x", specialty="ENT", specialty_slug="ent",
        locality="Nanded City", taluka="nanded", primary_source="google_maps",
        primary_source_url="u",
    )
    with patch(
        "apps.leads.management.commands.presence_run.tavily_search",
        side_effect=lambda q, **kw: (
            [{"url": "https://practo.com/x"}] if "practo" in q else []
        ),
    ):
        call_command("presence_run", stdout=StringIO())

    assert PresenceSignal.objects.filter(lead=lead, kind="practo", present=True).exists()
    assert PresenceSignal.objects.filter(lead=lead, kind="justdial", present=False).exists()
