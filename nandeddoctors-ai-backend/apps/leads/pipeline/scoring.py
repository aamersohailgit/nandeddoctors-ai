"""Fit-score calculation. See §6 of the design spec."""
from decimal import ROUND_HALF_UP, Decimal

SPECIALTY_WEIGHTS: dict[str, Decimal] = {
    "dermatologist": Decimal("1.00"),
    "gynecologist": Decimal("1.00"),
    "dentist": Decimal("1.00"),
    "plastic_surgeon": Decimal("1.00"),
    "orthopedic": Decimal("0.90"),
    "ent": Decimal("0.90"),
    "ophthalmologist": Decimal("0.90"),
    "pediatrician": Decimal("0.90"),
    "cardiologist": Decimal("0.90"),
    "general_physician": Decimal("0.75"),
    "diabetologist": Decimal("0.75"),
    "gastroenterologist": Decimal("0.75"),
    "psychiatrist": Decimal("0.50"),
    "neurologist": Decimal("0.50"),
    "urologist": Decimal("0.50"),
}
_SPECIALTY_FLOOR = Decimal("0.30")


def specialty_weight(slug: str) -> Decimal:
    return SPECIALTY_WEIGHTS.get(slug, _SPECIALTY_FLOOR)


def presence_gap(
    has_website: bool, has_gmb: bool, has_booking: bool, has_practo_50plus: bool,
) -> Decimal:
    present = (
        Decimal("0.40") * int(has_website)
        + Decimal("0.25") * int(has_gmb)
        + Decimal("0.20") * int(has_booking)
        + Decimal("0.15") * int(has_practo_50plus)
    )
    return (Decimal("1.00") - present).quantize(Decimal("0.01"))


def reachability_score(has_phone: bool, has_email: bool) -> Decimal:
    if has_phone and has_email:
        return Decimal("1.00")
    if has_email:
        return Decimal("0.80")
    if has_phone:
        return Decimal("0.50")
    return Decimal("0.00")


def compute_fit_score(
    *,
    specialty_slug: str,
    has_website: bool,
    has_gmb: bool,
    has_booking: bool,
    has_practo_50plus: bool,
    has_phone: bool,
    has_email: bool,
) -> Decimal:
    raw = (
        specialty_weight(specialty_slug)
        * presence_gap(has_website, has_gmb, has_booking, has_practo_50plus)
        * reachability_score(has_phone, has_email)
        * Decimal("100")
    )
    return raw.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
