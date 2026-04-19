import pytest

from apps.leads.pipeline.normalize import normalize_name, normalize_specialty


@pytest.mark.parametrize("raw,expected", [
    ("Dr. Asha Rao", "asha rao"),
    ("DR.  ASHA   RAO", "asha rao"),
    ("Prof. (Dr.) A. Rao, MBBS MD", "a rao"),
    ("  Mr. Rajesh  ", "rajesh"),
])
def test_normalize_name(raw, expected):
    assert normalize_name(raw) == expected


@pytest.mark.parametrize("raw,slug", [
    ("Dermatologist", "dermatologist"),
    ("Skin & Hair Specialist", "dermatologist"),
    ("DERMATOLOGY", "dermatologist"),
    ("Obstetrician & Gynaecologist", "gynecologist"),
    ("OBG", "gynecologist"),
    ("Child Specialist", "pediatrician"),
    ("BDS, Dental Surgeon", "dentist"),
    ("General Physician", "general_physician"),
    ("", "unknown"),
    ("Time Traveler", "unknown"),
])
def test_normalize_specialty(raw, slug):
    assert normalize_specialty(raw) == slug
