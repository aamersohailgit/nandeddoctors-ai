"""Pure helpers for OTP flow — no Django imports so tests run without DB."""

import hashlib
import hmac
import re
import secrets
from typing import Literal

Channel = Literal["email", "whatsapp"]

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_PHONE_ALLOWED = re.compile(r"[^\d+]")


def detect_channel(identifier: str) -> Channel:
    """Return 'email' if the value looks like an email, else 'whatsapp'."""
    value = identifier.strip()
    return "email" if "@" in value else "whatsapp"


def normalise_identifier(identifier: str) -> str:
    """Canonicalise an email or phone before DB lookup.

    - Emails -> lowercase, stripped.
    - Phones -> digits only, then E.164 (assume +91 if 10 digits).
    """
    value = identifier.strip()
    if "@" in value:
        if not _EMAIL_RE.match(value):
            raise ValueError("invalid email")
        return value.lower()

    digits = _PHONE_ALLOWED.sub("", value)
    if digits.startswith("+"):
        e164 = digits
    elif len(digits) == 10:
        e164 = "+91" + digits
    elif len(digits) == 12 and digits.startswith("91"):
        e164 = "+" + digits
    else:
        raise ValueError("invalid phone")
    if not re.match(r"^\+\d{10,15}$", e164):
        raise ValueError("invalid phone")
    return e164


def generate_otp_code() -> str:
    """Crypto-random 6-digit code, uniform distribution."""
    return f"{secrets.randbelow(10**6):06d}"


def hash_otp_code(code: str, *, pepper: str) -> str:
    """HMAC-SHA256(code, pepper). Storing only the hash means a DB leak
    does not hand attackers active OTPs."""
    return hmac.new(pepper.encode(), code.encode(), hashlib.sha256).hexdigest()
