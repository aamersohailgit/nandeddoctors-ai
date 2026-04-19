"""Phase 1 — enumerate doctors in a taluka via Apify Google-Maps actor."""
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from apps.leads.models import Lead, LeadsPipelineRun, PresenceSignal, TALUKA_CHOICES
from apps.leads.pipeline.dedup import is_same_doctor
from apps.leads.pipeline.normalize import normalize_name, normalize_specialty
from apps.leads.services.apify import run_apify_actor

GOOGLE_MAPS_ACTOR_ID = "compass~crawler-google-places"
VALID_TALUKAS = {slug for slug, _ in TALUKA_CHOICES}


def _taluka_from_address(address: str) -> str | None:
    """Match taluka from address by checking the first comma-separated component."""
    if not address:
        return None
    # Use only the first component (e.g. "Nanded City" from "Nanded City, Nanded")
    # to avoid matching district name "nanded" in every Nanded-district address.
    first_part = address.split(",")[0].lower().strip()
    # Longest-match wins so "nanded city" doesn't accidentally match "nanded".
    matches = [slug for slug in VALID_TALUKAS if slug in first_part]
    if not matches:
        return None
    return max(matches, key=len)


class Command(BaseCommand):
    help = "Phase 1: census doctors in a Nanded-district taluka via Apify Google Maps."

    def add_arguments(self, parser) -> None:
        parser.add_argument("--taluka", required=True, choices=sorted(VALID_TALUKAS))
        parser.add_argument("--dry-run", action="store_true")
        parser.add_argument("--limit", type=int, default=0, help="0 = no limit")

    def handle(self, *args, **opts):
        taluka = opts["taluka"]
        dry = opts["dry_run"]
        limit = opts["limit"] or None

        safe_opts = {k: v for k, v in opts.items() if isinstance(v, (str, int, float, bool, type(None)))}
        run = LeadsPipelineRun.objects.create(phase="census", command_args_json=safe_opts)
        try:
            rows = run_apify_actor(GOOGLE_MAPS_ACTOR_ID, {
                "searchStringsArray": [f"doctors in {taluka}, Nanded"],
                "maxCrawledPlacesPerSearch": limit or 500,
                "language": "en",
            })
            run.rows_in = len(rows)

            written = 0
            with transaction.atomic():
                for row in rows:
                    addr_taluka = _taluka_from_address(row.get("address", ""))
                    if addr_taluka != taluka:
                        continue

                    full = row.get("title", "")
                    name = normalize_name(full)
                    if not name:
                        continue
                    spec_slug = normalize_specialty(row.get("category", ""))
                    locality = (row.get("address") or "").split(",")[0].strip() or taluka

                    existing = Lead.objects.filter(taluka=taluka)
                    match = next(
                        (
                            lead
                            for lead in existing
                            if is_same_doctor(lead.normalized_name, lead.locality, name, locality)
                        ),
                        None,
                    )
                    if match:
                        lead = match
                    else:
                        if dry:
                            self.stdout.write(f"DRY CREATE: {full}")
                            continue
                        lead = Lead.objects.create(
                            full_name=full.strip(),
                            normalized_name=name,
                            specialty=row.get("category", ""),
                            specialty_slug=spec_slug,
                            locality=locality,
                            taluka=taluka,
                            primary_source="google_maps",
                            primary_source_url=row.get("url", ""),
                            raw_json=row,
                        )
                        written += 1

                    if not dry:
                        website = row.get("website")
                        # For website: only write if this row has a URL
                        # (never downgrade present=True to False via a dedup row).
                        if website:
                            PresenceSignal.objects.update_or_create(
                                lead=lead, kind="website",
                                defaults={
                                    "present": True,
                                    "url": website,
                                    "raw_json": row,
                                },
                            )
                        else:
                            # Create a absent stub only if no signal exists yet.
                            PresenceSignal.objects.get_or_create(
                                lead=lead, kind="website",
                                defaults={
                                    "present": False,
                                    "url": "",
                                    "raw_json": row,
                                },
                            )
                        PresenceSignal.objects.update_or_create(
                            lead=lead, kind="gmb",
                            defaults={
                                "present": True,
                                "url": row.get("url", ""),
                                "review_count": row.get("reviewsCount"),
                                "rating": row.get("totalScore"),
                                "raw_json": row,
                            },
                        )

            run.rows_written = written
            run.status = "ok"
        except Exception as exc:
            run.status = "failed"
            run.error = str(exc)
            raise
        finally:
            run.finished_at = timezone.now()
            run.save()
        self.stdout.write(self.style.SUCCESS(f"census ok: wrote {run.rows_written} leads"))
