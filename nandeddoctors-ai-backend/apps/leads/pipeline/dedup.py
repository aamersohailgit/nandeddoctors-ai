"""Fuzzy dedup: two rows with similar normalized names in the same locality are the same doctor."""
from rapidfuzz import fuzz

SIMILARITY_THRESHOLD = 88  # 0-100; rapidfuzz.fuzz.token_set_ratio


def is_same_doctor(name_a: str, locality_a: str, name_b: str, locality_b: str) -> bool:
    """Return True if the two (name, locality) pairs likely refer to the same doctor.

    Locality must match exactly (case-insensitive). Names are compared with rapidfuzz
    token_set_ratio which is robust to extra initials and word reordering.
    """
    if locality_a.strip().lower() != locality_b.strip().lower():
        return False
    score = fuzz.token_set_ratio(name_a, name_b)
    return score >= SIMILARITY_THRESHOLD
