"""Regex-based contact extractor. Returns normalized emails + E.164 phones."""
import re

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
# Matches Indian mobiles with optional country code prefix.
# Captures the raw 10-digit number (stripping spaces/dashes between digits).
_RAW_PHONE_RE = re.compile(
    r"(?:\+?91[\s-]?)?([6-9][\d\s-]{8,12}[0-9])"
)
_DIGIT_RE = re.compile(r"\d")


def _normalize_phone(raw: str) -> str | None:
    """Strip formatting, return E.164 +91XXXXXXXXXX or None if not 10 digits."""
    digits = "".join(_DIGIT_RE.findall(raw))
    if len(digits) == 12 and digits.startswith("91"):
        digits = digits[2:]
    if len(digits) == 10 and digits[0] in "6789":
        return f"+91{digits}"
    return None


def extract_contacts(text: str) -> dict[str, list[str]]:
    if not text:
        return {"emails": [], "phones": []}
    emails = sorted({m.lower() for m in EMAIL_RE.findall(text)})
    phones_raw = [_normalize_phone(m) for m in _RAW_PHONE_RE.findall(text)]
    phones = sorted({p for p in phones_raw if p is not None})
    return {"emails": emails, "phones": phones}
