"""Name + specialty normalizers used by census + dedup."""
import re

_TITLE_RE = re.compile(
    r"\b(dr|doctor|prof|professor|mr|mrs|ms|shri|smt)\.?\b", re.IGNORECASE
)
_CREDENTIAL_RE = re.compile(
    r",?\s*(mbbs|md|ms|mch|dm|dnb|bds|mds|phd|bams|bhms|dgo|dlo|dch|frcs|fic[a-z]+)\b.*",
    re.IGNORECASE,
)
_PAREN_RE = re.compile(r"\([^)]*\)")
_NON_ALPHA_RE = re.compile(r"[^a-z\s]")
_WS_RE = re.compile(r"\s+")


def normalize_name(raw: str) -> str:
    if not raw:
        return ""
    s = raw.lower()
    s = _PAREN_RE.sub(" ", s)
    s = _CREDENTIAL_RE.sub("", s)
    s = _TITLE_RE.sub("", s)
    s = _NON_ALPHA_RE.sub(" ", s)
    s = _WS_RE.sub(" ", s).strip()
    return s


SPECIALTY_MAP: dict[str, str] = {
    # dermatologist
    "dermatologist": "dermatologist",
    "dermatology": "dermatologist",
    "skin specialist": "dermatologist",
    "skin hair specialist": "dermatologist",
    "cosmetologist": "dermatologist",
    # gynecologist
    "gynecologist": "gynecologist",
    "gynaecologist": "gynecologist",
    "obstetrician gynaecologist": "gynecologist",
    "obstetrician gynecologist": "gynecologist",
    "obg": "gynecologist",
    "ivf specialist": "gynecologist",
    # dentist
    "dentist": "dentist",
    "dental surgeon": "dentist",
    "bds dental surgeon": "dentist",
    "orthodontist": "dentist",
    # orthopedic
    "orthopedic": "orthopedic",
    "orthopaedic": "orthopedic",
    "orthopaedic surgeon": "orthopedic",
    "bone joint specialist": "orthopedic",
    # pediatrician
    "pediatrician": "pediatrician",
    "paediatrician": "pediatrician",
    "child specialist": "pediatrician",
    # ent
    "ent": "ent",
    "ear nose throat": "ent",
    "otolaryngologist": "ent",
    # ophthalmologist
    "ophthalmologist": "ophthalmologist",
    "eye specialist": "ophthalmologist",
    # cardiology
    "cardiologist": "cardiologist",
    "heart specialist": "cardiologist",
    # general physician
    "general physician": "general_physician",
    "physician": "general_physician",
    "family physician": "general_physician",
    # diabetologist
    "diabetologist": "diabetologist",
    # gastro
    "gastroenterologist": "gastroenterologist",
    # plastic surgeon
    "plastic surgeon": "plastic_surgeon",
    "cosmetic surgeon": "plastic_surgeon",
    # psychiatrist
    "psychiatrist": "psychiatrist",
    "mental health": "psychiatrist",
    # neurologist
    "neurologist": "neurologist",
    # urologist
    "urologist": "urologist",
}


def normalize_specialty(raw: str) -> str:
    if not raw:
        return "unknown"
    s = raw.lower()
    s = _NON_ALPHA_RE.sub(" ", s)
    s = _WS_RE.sub(" ", s).strip()
    # Try the whole string first, then prefix tokens.
    if s in SPECIALTY_MAP:
        return SPECIALTY_MAP[s]
    for key, slug in SPECIALTY_MAP.items():
        if key in s:
            return slug
    return "unknown"
