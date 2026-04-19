"""Markdown market-report generator. Reads from DB, returns a string."""
from collections import Counter
from datetime import date

from apps.leads.models import ContactSignal, Lead, PresenceSignal


def _pct(n: int, total: int) -> str:
    return f"{(n / total * 100):.1f}%" if total else "0.0%"


def generate_market_report() -> str:
    total = Lead.objects.count()
    if total == 0:
        return "# Nanded District Lead Report\n\n_No leads in database._\n"

    specialty_counts = Counter(
        Lead.objects.values_list("specialty_slug", flat=True)
    )
    taluka_counts = Counter(
        Lead.objects.values_list("taluka", flat=True)
    )

    with_website = PresenceSignal.objects.filter(kind="website", present=True).count()
    with_gmb = PresenceSignal.objects.filter(kind="gmb", present=True).count()
    with_practo = PresenceSignal.objects.filter(kind="practo", present=True).count()
    with_booking = PresenceSignal.objects.filter(booking_available=True).count()

    reachable = (
        ContactSignal.objects.filter(channel="phone").values("lead").distinct().count()
    )

    lines = [
        f"# Nanded District Lead Report — {date.today().isoformat()}",
        "",
        f"**Total doctors found:** {total}",
        "",
        "## Digital presence",
        f"- Own website: {with_website} ({_pct(with_website, total)})",
        f"- Google Business listing: {with_gmb} ({_pct(with_gmb, total)})",
        f"- Practo profile: {with_practo} ({_pct(with_practo, total)})",
        f"- Online booking available: {with_booking} ({_pct(with_booking, total)})",
        "",
        "## Reachability",
        f"- Has a phone number: {reachable} ({_pct(reachable, total)})",
        "",
        "## Top specialties",
    ]
    for slug, n in specialty_counts.most_common(10):
        lines.append(f"- {slug}: {n} ({_pct(n, total)})")
    lines += ["", "## By taluka"]
    for slug, n in taluka_counts.most_common():
        lines.append(f"- {slug}: {n}")
    lines.append("")
    return "\n".join(lines)
