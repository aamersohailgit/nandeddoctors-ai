# apps/leads/management/commands/presence_run.py
from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.leads.models import Lead, LeadsPipelineRun, PresenceSignal
from apps.leads.services.tavily import tavily_search

SITE_CHECKS = [
    ("practo", "site:practo.com"),
    ("justdial", "site:justdial.com"),
    ("facebook", "site:facebook.com"),
]


class Command(BaseCommand):
    help = "Phase 2: enrich PresenceSignal for each lead."

    def handle(self, *args, **opts):
        safe_opts = {
            k: v for k, v in opts.items()
            if isinstance(v, (str, int, float, bool, type(None)))
        }
        run = LeadsPipelineRun.objects.create(phase="presence", command_args_json=safe_opts)
        total = Lead.objects.count()
        run.rows_in = total
        written = 0
        try:
            for lead in Lead.objects.all():
                for kind, site_q in SITE_CHECKS:
                    q = f"{site_q} {lead.full_name} {lead.locality}"
                    results = tavily_search(q, max_results=3)
                    matched = next(
                        (r for r in results if site_q.split(":")[1] in r.get("url", "")),
                        None,
                    )
                    PresenceSignal.objects.update_or_create(
                        lead=lead, kind=kind,
                        defaults={
                            "present": bool(matched),
                            "url": (matched or {}).get("url", ""),
                            "raw_json": matched or {},
                        },
                    )
                    written += 1
            run.rows_written = written
            run.status = "ok"
        except Exception as exc:
            run.status = "failed"
            run.error = str(exc)
            raise
        finally:
            run.finished_at = timezone.now()
            run.save()
        self.stdout.write(self.style.SUCCESS(f"presence ok: {written} signals"))
