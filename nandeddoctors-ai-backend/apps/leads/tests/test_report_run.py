# apps/leads/tests/test_report_run.py
from io import StringIO
from pathlib import Path

import pytest
from django.core.management import call_command

from apps.leads.models import Lead


@pytest.mark.django_db
def test_report_run_writes_markdown_file(tmp_path, settings):
    settings.LEADS_REPORTS_DIR = str(tmp_path)
    Lead.objects.create(
        full_name="Dr A", normalized_name="a", specialty="Derma",
        specialty_slug="dermatologist", locality="Nanded City", taluka="nanded",
        primary_source="google_maps", primary_source_url="u",
    )
    call_command("report_run", stdout=StringIO())
    files = list(Path(tmp_path).glob("*.md"))
    assert len(files) == 1
    assert "Nanded District Lead Report" in files[0].read_text()
