# apps/leads/management/commands/leads_erase.py
from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.leads.models import ContactSignal, Lead, LeadsPipelineRun


class Command(BaseCommand):
    help = "DPDP erasure: hard-delete contacts, anonymize lead."

    def add_arguments(self, parser) -> None:
        parser.add_argument("--lead-id", required=True)

    def handle(self, *args, **opts):
        safe_opts = {
            k: v for k, v in opts.items()
            if isinstance(v, (str, int, float, bool, type(None)))
        }
        run = LeadsPipelineRun.objects.create(phase="erase", command_args_json=safe_opts)
        try:
            lead = Lead.objects.get(id=opts["lead_id"])
            ContactSignal.objects.filter(lead=lead).delete()
            lead.full_name = "REDACTED"
            lead.normalized_name = f"redacted-{lead.id}"
            lead.notes = ""
            lead.raw_json = {}
            lead.erasure_requested_at = timezone.now()
            lead.save()
            run.rows_written = 1
            run.status = "ok"
            self.stdout.write(self.style.SUCCESS(f"erased {lead.id}"))
        except Exception as exc:
            run.status = "failed"
            run.error = str(exc)
            raise
        finally:
            run.finished_at = timezone.now()
            run.save()
