import pytest
from django.db import IntegrityError

from apps.leads.models import ContactSignal, Lead, PresenceSignal


@pytest.mark.django_db
def test_lead_created_with_defaults():
    lead = Lead.objects.create(
        full_name="Dr. Asha Rao",
        normalized_name="asha rao",
        specialty="Dermatology",
        specialty_slug="dermatologist",
        locality="Nanded City",
        taluka="nanded",
        primary_source="practo",
        primary_source_url="https://practo.com/asha-rao",
    )
    assert lead.status == "new"
    assert lead.erasure_requested_at is None


@pytest.mark.django_db
def test_presence_signal_unique_per_kind():
    lead = Lead.objects.create(
        full_name="Dr. B", normalized_name="b", specialty="ENT",
        specialty_slug="ent", locality="Degloor", taluka="degloor",
        primary_source="justdial", primary_source_url="https://jd/b",
    )
    PresenceSignal.objects.create(lead=lead, kind="website", present=False)
    with pytest.raises(IntegrityError):
        PresenceSignal.objects.create(lead=lead, kind="website", present=True)


@pytest.mark.django_db
def test_contact_signal_unique_per_triple():
    lead = Lead.objects.create(
        full_name="Dr. C", normalized_name="c", specialty="ortho",
        specialty_slug="orthopedic", locality="Kinwat", taluka="kinwat",
        primary_source="tavily", primary_source_url="https://t/c",
    )
    ContactSignal.objects.create(
        lead=lead, channel="phone", value="+919876543210",
        source="practo", confidence=0.8,
    )
    with pytest.raises(IntegrityError):
        ContactSignal.objects.create(
            lead=lead, channel="phone", value="+919876543210",
            source="justdial", confidence=0.7,
        )
