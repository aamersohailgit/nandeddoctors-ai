from decimal import Decimal

from apps.leads.pipeline.scoring import (
    compute_fit_score, presence_gap, reachability_score, specialty_weight,
)


def test_specialty_weight_top_tier():
    assert specialty_weight("dermatologist") == Decimal("1.00")
    assert specialty_weight("gynecologist") == Decimal("1.00")


def test_specialty_weight_mid_tier():
    assert specialty_weight("ent") == Decimal("0.90")


def test_specialty_weight_unknown_is_floor():
    assert specialty_weight("unknown") == Decimal("0.30")


def test_presence_gap_full_presence_is_zero():
    gap = presence_gap(
        has_website=True, has_gmb=True, has_booking=True, has_practo_50plus=True,
    )
    assert gap == Decimal("0.00")


def test_presence_gap_nothing_is_one():
    gap = presence_gap(False, False, False, False)
    assert gap == Decimal("1.00")


def test_presence_gap_only_practo():
    # 1 - (0.15 * 1) = 0.85
    gap = presence_gap(False, False, False, True)
    assert gap == Decimal("0.85")


def test_reachability_none():
    assert reachability_score(has_phone=False, has_email=False) == Decimal("0.00")


def test_reachability_phone_only():
    assert reachability_score(True, False) == Decimal("0.50")


def test_reachability_both():
    assert reachability_score(True, True) == Decimal("1.00")


def test_compute_fit_score_best_case():
    # derma (1.0) * full_gap (1.0) * both (1.0) * 100 = 100.00
    assert compute_fit_score(
        specialty_slug="dermatologist",
        has_website=False, has_gmb=False, has_booking=False, has_practo_50plus=False,
        has_phone=True, has_email=True,
    ) == Decimal("100.00")


def test_compute_fit_score_dead_zero_no_contact():
    # reachability 0 → fit 0
    assert compute_fit_score(
        specialty_slug="dermatologist",
        has_website=False, has_gmb=False, has_booking=False, has_practo_50plus=False,
        has_phone=False, has_email=False,
    ) == Decimal("0.00")
