# apps/leads/tests/test_census_run.py
from io import StringIO
from unittest.mock import patch

import pytest
from django.core.management import call_command

from apps.leads.models import Lead, LeadsPipelineRun, PresenceSignal

FIXTURE = [
    {
        "title": "Dr. Asha Rao - Dermatologist",
        "category": "Dermatologist",
        "address": "Nanded City, Nanded",
        "website": "https://asharao.clinic",
        "phone": "+919876543210",
        "url": "https://maps.google.com/?cid=1",
    },
    {
        "title": "Prof. Dr. Asha  Rao",
        "category": "Skin Specialist",
        "address": "Nanded City, Nanded",
        "url": "https://maps.google.com/?cid=2",
    },
    {
        "title": "Dr. B Kumar",
        "category": "ENT",
        "address": "Degloor, Nanded",
        "url": "https://maps.google.com/?cid=3",
    },
]


@pytest.mark.django_db
def test_census_run_dedups_and_upserts():
    with patch(
        "apps.leads.management.commands.census_run.run_apify_actor",
        return_value=FIXTURE,
    ):
        call_command("census_run", "--taluka=nanded", stdout=StringIO())
        # Second call should be idempotent
        call_command("census_run", "--taluka=nanded", stdout=StringIO())

    assert Lead.objects.filter(taluka="nanded").count() == 1
    # Degloor entry should have been skipped because --taluka=nanded filter
    assert not Lead.objects.filter(taluka="degloor").exists()
    lead = Lead.objects.get(taluka="nanded")
    assert lead.specialty_slug == "dermatologist"
    assert PresenceSignal.objects.filter(lead=lead, kind="website", present=True).exists()
    assert LeadsPipelineRun.objects.filter(phase="census", status="ok").count() == 2
