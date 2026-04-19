# apps/leads/tests/test_leads_erase.py
from io import StringIO

import pytest
from django.core.management import call_command

from apps.leads.models import ContactSignal, Lead


@pytest.mark.django_db
def test_erase_removes_contacts_and_anonymizes_lead():
    lead = Lead.objects.create(
        full_name="Dr A", normalized_name="a", specialty="Derma",
        specialty_slug="dermatologist", locality="Nanded City", taluka="nanded",
        primary_source="google_maps", primary_source_url="u",
        raw_json={"some": "pii"},
    )
    ContactSignal.objects.create(
        lead=lead, channel="phone", value="+919876543210",
        source="practo", confidence=0.8,
    )

    call_command("leads_erase", f"--lead-id={lead.id}", stdout=StringIO())

    lead.refresh_from_db()
    assert lead.full_name == "REDACTED"
    assert lead.raw_json == {}
    assert lead.erasure_requested_at is not None
    assert ContactSignal.objects.filter(lead=lead).count() == 0
