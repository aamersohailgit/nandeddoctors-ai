# apps/leads/management/commands/score_run.py
from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.leads.models import ContactSignal, Lead, LeadScore, LeadsPipelineRun, PresenceSignal
from apps.leads.pipeline.scoring import (
    compute_fit_score,
    presence_gap,
    reachability_score,
    specialty_weight,
)


def _presence(lead: Lead, kind: str, *, min_reviews: int | None = None) -> bool:
    qs = PresenceSignal.objects.filter(lead=lead, kind=kind, present=True)
    if min_reviews is not None:
        qs = qs.filter(review_count__gte=min_reviews)
    return qs.exists()


class Command(BaseCommand):
    help = "Phase 4: (re)compute LeadScore for every lead."

    def handle(self, *args, **opts):
        safe_opts = {
            k: v for k, v in opts.items()
            if isinstance(v, (str, int, float, bool, type(None)))
        }
        run = LeadsPipelineRun.objects.create(phase="score", command_args_json=safe_opts)
        written = 0
        try:
            total = Lead.objects.count()
            run.rows_in = total
            for lead in Lead.objects.all():
                has_phone = ContactSignal.objects.filter(lead=lead, channel="phone").exists()
                has_email = ContactSignal.objects.filter(lead=lead, channel="email").exists()
                has_website = _presence(lead, "website")
                has_gmb = _presence(lead, "gmb")
                has_booking = PresenceSignal.objects.filter(
                    lead=lead, booking_available=True,
                ).exists()
                has_practo_50 = _presence(lead, "practo", min_reviews=50)

                fit = compute_fit_score(
                    specialty_slug=lead.specialty_slug,
                    has_website=has_website,
                    has_gmb=has_gmb,
                    has_booking=has_booking,
                    has_practo_50plus=has_practo_50,
                    has_phone=has_phone,
                    has_email=has_email,
                )
                LeadScore.objects.update_or_create(
                    lead=lead,
                    defaults={
                        "specialty_weight": specialty_weight(lead.specialty_slug),
                        "presence_gap": presence_gap(
                            has_website, has_gmb, has_booking, has_practo_50,
                        ),
                        "reachability": reachability_score(has_phone, has_email),
                        "fit_score": fit,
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
        self.stdout.write(self.style.SUCCESS(f"score ok: {written} scores"))
