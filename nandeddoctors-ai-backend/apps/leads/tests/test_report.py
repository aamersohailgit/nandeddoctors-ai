import pytest

from apps.leads.models import ContactSignal, Lead, PresenceSignal
from apps.leads.pipeline.report import generate_market_report


@pytest.mark.django_db
def test_report_includes_totals_and_percentages():
    for i in range(3):
        lead = Lead.objects.create(
            full_name=f"Dr {i}", normalized_name=f"d {i}", specialty="Derma",
            specialty_slug="dermatologist", locality="Nanded City", taluka="nanded",
            primary_source="practo", primary_source_url=f"u{i}",
        )
        PresenceSignal.objects.create(lead=lead, kind="website", present=(i == 0))
        PresenceSignal.objects.create(lead=lead, kind="gmb", present=(i < 2))
        if i >= 1:
            ContactSignal.objects.create(
                lead=lead, channel="phone", value=f"+91{i}", source="practo", confidence=0.8,
            )

    md = generate_market_report()
    assert "3" in md  # total
    assert "dermatologist" in md
    assert "%" in md
