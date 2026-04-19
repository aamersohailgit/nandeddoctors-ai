# apps/leads/management/commands/report_run.py
from datetime import date
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.leads.models import LeadsPipelineRun
from apps.leads.pipeline.report import generate_market_report


class Command(BaseCommand):
    help = "Phase 5: emit market-report markdown to LEADS_REPORTS_DIR."

    def handle(self, *args, **opts):
        safe_opts = {
            k: v for k, v in opts.items()
            if isinstance(v, (str, int, float, bool, type(None)))
        }
        run = LeadsPipelineRun.objects.create(phase="report", command_args_json=safe_opts)
        try:
            content = generate_market_report()
            out_dir = Path(
                getattr(settings, "LEADS_REPORTS_DIR", "docs/leads/reports")
            )
            out_dir.mkdir(parents=True, exist_ok=True)
            path = out_dir / f"{date.today().isoformat()}-nanded-district.md"
            path.write_text(content)
            run.rows_written = 1
            run.status = "ok"
            self.stdout.write(self.style.SUCCESS(f"report written: {path}"))
        except Exception as exc:
            run.status = "failed"
            run.error = str(exc)
            raise
        finally:
            run.finished_at = timezone.now()
            run.save()
