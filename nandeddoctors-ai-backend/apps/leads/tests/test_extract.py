# apps/leads/tests/test_extract.py
from apps.leads.pipeline.extract import extract_contacts

MD = """
Contact us at dr.a@clinic.in or call +91 98765 43210. Also WhatsApp 9876543211.
Alt: info@example.com, 022-1234567.
"""


def test_extract_emails_and_phones():
    out = extract_contacts(MD)
    assert "dr.a@clinic.in" in out["emails"]
    assert "info@example.com" in out["emails"]
    assert "+919876543210" in out["phones"]
    assert "+919876543211" in out["phones"]
