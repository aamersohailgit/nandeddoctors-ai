# apps/leads/tests/test_contact_run.py
from io import StringIO
from unittest.mock import patch

import pytest
from django.core.management import call_command

from apps.leads.models import ContactSignal, Lead, PresenceSignal


@pytest.mark.django_db
def test_contact_run_extracts_from_clinic_website():
    lead = Lead.objects.create(
        full_name="Dr X", normalized_name="x", specialty="ENT", specialty_slug="ent",
        locality="Nanded City", taluka="nanded", primary_source="google_maps",
        primary_source_url="u",
    )
    PresenceSignal.objects.create(
        lead=lead, kind="website", present=True, url="https://x.clinic",
    )
    md = "Call +91 98765 43210, email dr@x.clinic."
    with patch(
        "apps.leads.management.commands.contact_run.firecrawl_scrape",
        return_value=md,
    ):
        call_command("contact_run", stdout=StringIO())

    assert ContactSignal.objects.filter(
        lead=lead, channel="phone", value="+919876543210").exists()
    assert ContactSignal.objects.filter(
        lead=lead, channel="email", value="dr@x.clinic").exists()
