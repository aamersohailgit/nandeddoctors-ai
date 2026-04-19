# apps/leads/tests/test_score_run.py
from io import StringIO

import pytest
from django.core.management import call_command

from apps.leads.models import ContactSignal, Lead, LeadScore, PresenceSignal


@pytest.mark.django_db
def test_score_run_writes_scores_for_all_leads():
    lead = Lead.objects.create(
        full_name="Dr X", normalized_name="x", specialty="Derma",
        specialty_slug="dermatologist", locality="Nanded City", taluka="nanded",
        primary_source="google_maps", primary_source_url="u",
    )
    PresenceSignal.objects.create(lead=lead, kind="website", present=False)
    ContactSignal.objects.create(
        lead=lead, channel="phone", value="+919876543210", source="practo", confidence=0.8,
    )

    call_command("score_run", stdout=StringIO())
    score = LeadScore.objects.get(lead=lead)
    assert score.fit_score > 0
