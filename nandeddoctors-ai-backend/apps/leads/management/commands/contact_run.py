# apps/leads/management/commands/contact_run.py
from decimal import Decimal

from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.leads.models import ContactSignal, Lead, LeadsPipelineRun, PresenceSignal
from apps.leads.pipeline.extract import extract_contacts
from apps.leads.services.firecrawl import firecrawl_scrape


class Command(BaseCommand):
    help = "Phase 3: enrich ContactSignal by scraping known clinic websites."

    def handle(self, *args, **opts):
        safe_opts = {
            k: v for k, v in opts.items()
            if isinstance(v, (str, int, float, bool, type(None)))
        }
        run = LeadsPipelineRun.objects.create(phase="contact", command_args_json=safe_opts)
        written = 0
        total = 0
        try:
            leads_with_site = Lead.objects.filter(
                presence_signals__kind="website",
                presence_signals__present=True,
            ).distinct()
            total = leads_with_site.count()
            run.rows_in = total

            for lead in leads_with_site:
                site = PresenceSignal.objects.filter(lead=lead, kind="website").first()
                if not site or not site.url:
                    continue
                md = firecrawl_scrape(site.url)
                out = extract_contacts(md)
                for phone in out["phones"]:
                    _, created = ContactSignal.objects.update_or_create(
                        lead=lead, channel="phone", value=phone,
                        defaults={
                            "source": "clinic_website",
                            "confidence": Decimal("0.90"),
                        },
                    )
                    if created:
                        written += 1
                for email in out["emails"]:
                    _, created = ContactSignal.objects.update_or_create(
                        lead=lead, channel="email", value=email,
                        defaults={
                            "source": "clinic_website",
                            "confidence": Decimal("0.90"),
                        },
                    )
                    if created:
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
        self.stdout.write(self.style.SUCCESS(f"contact ok: {written} new signals"))
