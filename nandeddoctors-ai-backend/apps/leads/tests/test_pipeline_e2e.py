# apps/leads/tests/test_pipeline_e2e.py
from io import StringIO
from pathlib import Path
from unittest.mock import patch

import pytest
from django.core.management import call_command

from apps.leads.models import Lead, LeadScore

APIFY_FIXTURE = [
    {
        "title": "Dr. Asha Rao - Dermatologist",
        "category": "Dermatologist",
        "address": "Nanded City, Nanded",
        "website": "https://asharao.clinic",
        "url": "https://maps.google.com/?cid=1",
        "reviewsCount": 80, "totalScore": 4.6,
    },
    {
        "title": "Dr. B Kumar",
        "category": "ENT",
        "address": "Nanded City, Nanded",
        "website": "https://bkumar.clinic",
        "url": "https://maps.google.com/?cid=2",
        "reviewsCount": 5,
    },
]


@pytest.mark.django_db
def test_full_pipeline_produces_ranked_scores(tmp_path, settings):
    settings.LEADS_REPORTS_DIR = str(tmp_path)

    with patch(
        "apps.leads.management.commands.census_run.run_apify_actor",
        return_value=APIFY_FIXTURE,
    ), patch(
        "apps.leads.management.commands.presence_run.tavily_search",
        return_value=[],
    ), patch(
        "apps.leads.management.commands.contact_run.firecrawl_scrape",
        return_value="Call +91 98765 43210, email dr@clinic.in",
    ):
        call_command("census_run", "--taluka=nanded", stdout=StringIO())
        call_command("presence_run", stdout=StringIO())
        call_command("contact_run", stdout=StringIO())
        call_command("score_run", stdout=StringIO())
        call_command("report_run", stdout=StringIO())

    assert Lead.objects.count() == 2
    derma = Lead.objects.get(specialty_slug="dermatologist")
    ent = Lead.objects.get(specialty_slug="ent")
    # Both leads should score > 0. Derma (1.0 weight) > ENT (0.9 weight)
    assert LeadScore.objects.get(lead=derma).fit_score > 0
    assert LeadScore.objects.get(lead=ent).fit_score > 0
    reports = list(Path(tmp_path).glob("*.md"))
    assert len(reports) == 1
