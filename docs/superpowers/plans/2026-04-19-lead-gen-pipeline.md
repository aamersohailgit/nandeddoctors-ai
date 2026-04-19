# Lead-Gen Pipeline Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a local-only Django pipeline + five Claude Code sub-agents that census Nanded-district doctors, measure their digital presence, enrich contacts, rank by fit, and produce a ranked lead list + market report in Supabase.

**Architecture:** New `apps/leads/` Django app owns all models, service clients (Tavily/Exa/Firecrawl/Apify), pipeline logic, and management commands. Five Claude Code sub-agents in `.claude/agents/` orchestrate the phases, coordinating exclusively through Supabase tables (no shared in-process state). Vercel is not involved — pipeline runs locally against the `dev`/`uat` Supabase.

**Tech Stack:** Django 5.2, DRF, Postgres (Supabase), pytest-django, httpx, respx (HTTP mocking), rapidfuzz (fuzzy dedup), existing APIs (Tavily, Exa, Firecrawl, Apify).

**Spec:** `docs/superpowers/specs/2026-04-19-lead-gen-pipeline-design.md`

---

## Task 0: Add runtime + test dependencies

**Files:**
- Modify: `nandeddoctors-ai-backend/pyproject.toml`

- [ ] **Step 1: Add dependencies**

In `[project].dependencies`, append:
```
  "httpx~=0.27",
  "rapidfuzz~=3.9",
```

In `[project.optional-dependencies].test`, append:
```
  "respx~=0.21",
```

- [ ] **Step 2: Install**

Run: `cd nandeddoctors-ai-backend && uv pip install -e ".[test]"` (or `pip install -e ".[test]"`)
Expected: resolves without conflicts.

- [ ] **Step 3: Commit**

```bash
git add nandeddoctors-ai-backend/pyproject.toml
git commit -m "deps(leads): httpx, rapidfuzz, respx for lead-gen pipeline"
```

---

## Task 1: Scaffold `apps/leads` app

**Files:**
- Create: `nandeddoctors-ai-backend/apps/leads/__init__.py` (empty)
- Create: `nandeddoctors-ai-backend/apps/leads/apps.py`
- Create: `nandeddoctors-ai-backend/apps/leads/admin.py` (stub)
- Create: `nandeddoctors-ai-backend/apps/leads/migrations/__init__.py` (empty)
- Modify: `nandeddoctors-ai-backend/config/settings.py` — add `"apps.leads"` to `INSTALLED_APPS`

- [ ] **Step 1: Create app skeleton**

`apps/leads/apps.py`:
```python
from django.apps import AppConfig


class LeadsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.leads"
    verbose_name = "Leads (B2B outreach pipeline)"
```

`apps/leads/admin.py`:
```python
# Registration happens in Task 20 once models exist.
```

- [ ] **Step 2: Register in settings**

In `config/settings.py`, append to `INSTALLED_APPS`:
```python
    "apps.leads",
```

- [ ] **Step 3: Verify**

Run: `cd nandeddoctors-ai-backend && python manage.py check`
Expected: `System check identified no issues (0 silenced).`

- [ ] **Step 4: Commit**

```bash
git add nandeddoctors-ai-backend/apps/leads nandeddoctors-ai-backend/config/settings.py
git commit -m "feat(leads): scaffold apps.leads Django app"
```

---

## Task 2: Models + initial migration

**Files:**
- Create: `nandeddoctors-ai-backend/apps/leads/models.py`
- Create: `nandeddoctors-ai-backend/apps/leads/tests/__init__.py` (empty)
- Create: `nandeddoctors-ai-backend/apps/leads/tests/test_models.py`

- [ ] **Step 1: Write failing test for `Lead` uniqueness**

`apps/leads/tests/test_models.py`:
```python
import pytest
from django.db import IntegrityError

from apps.leads.models import ContactSignal, Lead, PresenceSignal


@pytest.mark.django_db
def test_lead_created_with_defaults():
    lead = Lead.objects.create(
        full_name="Dr. Asha Rao",
        normalized_name="asha rao",
        specialty="Dermatology",
        specialty_slug="dermatologist",
        locality="Nanded City",
        taluka="nanded",
        primary_source="practo",
        primary_source_url="https://practo.com/asha-rao",
    )
    assert lead.status == "new"
    assert lead.erasure_requested_at is None


@pytest.mark.django_db
def test_presence_signal_unique_per_kind():
    lead = Lead.objects.create(
        full_name="Dr. B", normalized_name="b", specialty="ENT",
        specialty_slug="ent", locality="Degloor", taluka="degloor",
        primary_source="justdial", primary_source_url="https://jd/b",
    )
    PresenceSignal.objects.create(lead=lead, kind="website", present=False)
    with pytest.raises(IntegrityError):
        PresenceSignal.objects.create(lead=lead, kind="website", present=True)


@pytest.mark.django_db
def test_contact_signal_unique_per_triple():
    lead = Lead.objects.create(
        full_name="Dr. C", normalized_name="c", specialty="ortho",
        specialty_slug="orthopedic", locality="Kinwat", taluka="kinwat",
        primary_source="tavily", primary_source_url="https://t/c",
    )
    ContactSignal.objects.create(
        lead=lead, channel="phone", value="+919876543210",
        source="practo", confidence=0.8,
    )
    with pytest.raises(IntegrityError):
        ContactSignal.objects.create(
            lead=lead, channel="phone", value="+919876543210",
            source="justdial", confidence=0.7,
        )
```

- [ ] **Step 2: Run test, confirm it fails**

Run: `cd nandeddoctors-ai-backend && pytest apps/leads/tests/test_models.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'apps.leads.models'` (or empty module).

- [ ] **Step 3: Write `models.py`**

`apps/leads/models.py`:
```python
"""Lead-gen pipeline models. See docs/superpowers/specs/2026-04-19-lead-gen-pipeline-design.md."""
import uuid

from django.db import models

LEAD_STATUS_CHOICES = [
    ("new", "New"),
    ("contacted", "Contacted"),
    ("interested", "Interested"),
    ("sold", "Sold"),
    ("dead", "Dead"),
    ("dnd", "Do not disturb"),
]

TALUKA_CHOICES = [
    (slug, slug.replace("_", " ").title())
    for slug in [
        "nanded", "degloor", "kinwat", "hadgaon", "mukhed", "biloli",
        "mudkhed", "ardhapur", "himayatnagar", "bhokar", "kandhar", "loha",
        "mahur", "naigaon", "umri", "deglur",
    ]
]

SOURCE_CHOICES = [
    ("practo", "Practo"), ("justdial", "JustDial"), ("google_maps", "Google Maps"),
    ("tavily", "Tavily"), ("exa", "Exa"), ("facebook", "Facebook"),
    ("clinic_website", "Clinic Website"), ("manual", "Manual"),
]


class Lead(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    full_name = models.TextField()
    normalized_name = models.TextField(db_index=True)
    specialty = models.TextField()
    specialty_slug = models.TextField(db_index=True)
    locality = models.TextField()
    taluka = models.TextField(choices=TALUKA_CHOICES, db_index=True)
    primary_source = models.TextField(choices=SOURCE_CHOICES)
    primary_source_url = models.TextField()
    raw_json = models.JSONField(default=dict, blank=True)
    status = models.TextField(choices=LEAD_STATUS_CHOICES, default="new", db_index=True)
    notes = models.TextField(blank=True, default="")
    erasure_requested_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        indexes = [models.Index(fields=["taluka", "specialty_slug"])]
        constraints = [
            models.UniqueConstraint(
                fields=["normalized_name", "locality"],
                name="uniq_lead_by_name_locality",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.full_name} ({self.specialty_slug}, {self.locality})"


class PresenceSignal(models.Model):
    KIND_CHOICES = [
        ("website", "Own website"), ("gmb", "Google Business"), ("practo", "Practo"),
        ("justdial", "JustDial"), ("facebook", "Facebook"), ("instagram", "Instagram"),
    ]
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    lead = models.ForeignKey(Lead, on_delete=models.CASCADE, related_name="presence_signals")
    kind = models.TextField(choices=KIND_CHOICES)
    present = models.BooleanField()
    url = models.TextField(blank=True, default="")
    review_count = models.IntegerField(null=True, blank=True)
    rating = models.DecimalField(max_digits=2, decimal_places=1, null=True, blank=True)
    booking_available = models.BooleanField(null=True, blank=True)
    last_checked_at = models.DateTimeField(auto_now=True)
    raw_json = models.JSONField(default=dict, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["lead", "kind"], name="uniq_presence_per_kind"),
        ]


class ContactSignal(models.Model):
    CHANNEL_CHOICES = [("phone", "Phone"), ("email", "Email"), ("whatsapp", "WhatsApp")]
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    lead = models.ForeignKey(Lead, on_delete=models.CASCADE, related_name="contact_signals")
    channel = models.TextField(choices=CHANNEL_CHOICES)
    value = models.TextField()
    source = models.TextField(choices=SOURCE_CHOICES)
    confidence = models.DecimalField(max_digits=3, decimal_places=2)
    is_personal_candidate = models.BooleanField(default=False)
    last_verified_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["lead", "channel", "value"],
                name="uniq_contact_per_lead_channel_value",
            ),
        ]


class LeadScore(models.Model):
    lead = models.OneToOneField(Lead, on_delete=models.CASCADE, primary_key=True,
                                related_name="score")
    specialty_weight = models.DecimalField(max_digits=3, decimal_places=2)
    presence_gap = models.DecimalField(max_digits=3, decimal_places=2)
    reachability = models.DecimalField(max_digits=3, decimal_places=2)
    fit_score = models.DecimalField(max_digits=4, decimal_places=2, db_index=True)
    computed_at = models.DateTimeField(auto_now=True)


class LeadsPipelineRun(models.Model):
    PHASE_CHOICES = [
        ("census", "Census"), ("presence", "Presence"), ("contact", "Contact"),
        ("score", "Score"), ("report", "Report"), ("erase", "Erase"),
    ]
    STATUS_CHOICES = [
        ("running", "Running"), ("ok", "Ok"),
        ("failed", "Failed"), ("cancelled", "Cancelled"),
    ]
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    phase = models.TextField(choices=PHASE_CHOICES, db_index=True)
    started_at = models.DateTimeField(auto_now_add=True)
    finished_at = models.DateTimeField(null=True, blank=True)
    status = models.TextField(choices=STATUS_CHOICES, default="running")
    rows_in = models.IntegerField(default=0)
    rows_written = models.IntegerField(default=0)
    api_cost_estimate_usd = models.DecimalField(max_digits=6, decimal_places=2,
                                                null=True, blank=True)
    error = models.TextField(blank=True, default="")
    command_args_json = models.JSONField(default=dict, blank=True)


class ScrapeCache(models.Model):
    PROVIDER_CHOICES = [
        ("tavily", "Tavily"), ("exa", "Exa"),
        ("firecrawl", "Firecrawl"), ("apify", "Apify"),
    ]
    cache_key = models.TextField(primary_key=True)  # sha256(provider + ':' + url_or_query)
    provider = models.TextField(choices=PROVIDER_CHOICES, db_index=True)
    payload_json = models.JSONField()
    fetched_at = models.DateTimeField(auto_now_add=True)
    ttl_seconds = models.IntegerField(default=86400)
```

- [ ] **Step 4: Make and apply migration**

Run: `cd nandeddoctors-ai-backend && python manage.py makemigrations leads && python manage.py migrate`
Expected: creates `apps/leads/migrations/0001_initial.py` and applies cleanly.

- [ ] **Step 5: Tests pass**

Run: `pytest apps/leads/tests/test_models.py -v`
Expected: 3 passed.

- [ ] **Step 6: Commit**

```bash
git add nandeddoctors-ai-backend/apps/leads/models.py \
        nandeddoctors-ai-backend/apps/leads/migrations/ \
        nandeddoctors-ai-backend/apps/leads/tests/
git commit -m "feat(leads): 6 models (Lead/PresenceSignal/ContactSignal/LeadScore/Run/Cache)"
```

---

## Task 3: Normalizer (`pipeline/normalize.py`)

**Files:**
- Create: `nandeddoctors-ai-backend/apps/leads/pipeline/__init__.py` (empty)
- Create: `nandeddoctors-ai-backend/apps/leads/pipeline/normalize.py`
- Create: `nandeddoctors-ai-backend/apps/leads/tests/test_normalize.py`

- [ ] **Step 1: Write failing test**

`apps/leads/tests/test_normalize.py`:
```python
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
```

- [ ] **Step 2: Run test, confirm failure**

Run: `pytest apps/leads/tests/test_normalize.py -v`
Expected: FAIL (module missing).

- [ ] **Step 3: Implement**

`apps/leads/pipeline/normalize.py`:
```python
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
```

- [ ] **Step 4: Tests pass**

Run: `pytest apps/leads/tests/test_normalize.py -v`
Expected: all parametrized cases pass.

- [ ] **Step 5: Commit**

```bash
git add nandeddoctors-ai-backend/apps/leads/pipeline/ \
        nandeddoctors-ai-backend/apps/leads/tests/test_normalize.py
git commit -m "feat(leads): name + specialty normalizer"
```

---

## Task 4: Dedup matcher (`pipeline/dedup.py`)

**Files:**
- Create: `nandeddoctors-ai-backend/apps/leads/pipeline/dedup.py`
- Create: `nandeddoctors-ai-backend/apps/leads/tests/test_dedup.py`

- [ ] **Step 1: Write failing test**

```python
# apps/leads/tests/test_dedup.py
from apps.leads.pipeline.dedup import is_same_doctor


def test_identical_names_same_locality_match():
    assert is_same_doctor("asha rao", "nanded city", "asha rao", "nanded city")


def test_title_variations_match():
    # normalized by caller, but test robustness on already-normalized input
    assert is_same_doctor("asha rao", "nanded city", "asha r rao", "nanded city")


def test_different_locality_blocks_match():
    assert not is_same_doctor("asha rao", "nanded city", "asha rao", "degloor")


def test_different_names_dont_match():
    assert not is_same_doctor("asha rao", "nanded city", "bhakti desai", "nanded city")


def test_typo_close_match():
    # "ashaa" vs "asha" should still match at 90+ similarity
    assert is_same_doctor("ashaa rao", "nanded city", "asha rao", "nanded city")
```

- [ ] **Step 2: Run, confirm failure**

Run: `pytest apps/leads/tests/test_dedup.py -v` → FAIL.

- [ ] **Step 3: Implement**

`apps/leads/pipeline/dedup.py`:
```python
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
```

- [ ] **Step 4: Tests pass**

Run: `pytest apps/leads/tests/test_dedup.py -v` → 5 passed.

- [ ] **Step 5: Commit**

```bash
git add nandeddoctors-ai-backend/apps/leads/pipeline/dedup.py \
        nandeddoctors-ai-backend/apps/leads/tests/test_dedup.py
git commit -m "feat(leads): fuzzy dedup matcher (rapidfuzz token_set_ratio)"
```

---

## Task 5: Scoring (`pipeline/scoring.py`)

**Files:**
- Create: `nandeddoctors-ai-backend/apps/leads/pipeline/scoring.py`
- Create: `nandeddoctors-ai-backend/apps/leads/tests/test_scoring.py`

- [ ] **Step 1: Write failing test**

```python
# apps/leads/tests/test_scoring.py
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
```

- [ ] **Step 2: Run, confirm failure**

Run: `pytest apps/leads/tests/test_scoring.py -v` → FAIL.

- [ ] **Step 3: Implement**

`apps/leads/pipeline/scoring.py`:
```python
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
```

- [ ] **Step 4: Tests pass**

Run: `pytest apps/leads/tests/test_scoring.py -v` → all pass.

- [ ] **Step 5: Commit**

```bash
git add nandeddoctors-ai-backend/apps/leads/pipeline/scoring.py \
        nandeddoctors-ai-backend/apps/leads/tests/test_scoring.py
git commit -m "feat(leads): fit-score formula (specialty * gap * reachability)"
```

---

## Task 6: ScrapeCache helper (`services/cache.py`)

**Files:**
- Create: `nandeddoctors-ai-backend/apps/leads/services/__init__.py` (empty)
- Create: `nandeddoctors-ai-backend/apps/leads/services/cache.py`
- Create: `nandeddoctors-ai-backend/apps/leads/tests/test_cache.py`

- [ ] **Step 1: Write failing test**

```python
# apps/leads/tests/test_cache.py
from datetime import timedelta

import pytest
from django.utils import timezone

from apps.leads.models import ScrapeCache
from apps.leads.services.cache import cache_get, cache_set


@pytest.mark.django_db
def test_set_then_get_hit():
    cache_set("tavily", "doctors in nanded", {"results": [1, 2, 3]})
    assert cache_get("tavily", "doctors in nanded") == {"results": [1, 2, 3]}


@pytest.mark.django_db
def test_get_miss_returns_none():
    assert cache_get("tavily", "never stored") is None


@pytest.mark.django_db
def test_expired_entry_returns_none():
    cache_set("exa", "q", {"v": 1}, ttl_seconds=10)
    row = ScrapeCache.objects.get()
    row.fetched_at = timezone.now() - timedelta(seconds=60)
    row.save()
    assert cache_get("exa", "q") is None


@pytest.mark.django_db
def test_set_is_idempotent_upsert():
    cache_set("tavily", "q", {"v": 1})
    cache_set("tavily", "q", {"v": 2})
    assert cache_get("tavily", "q") == {"v": 2}
    assert ScrapeCache.objects.count() == 1
```

- [ ] **Step 2: Run, confirm failure**

Run: `pytest apps/leads/tests/test_cache.py -v` → FAIL.

- [ ] **Step 3: Implement**

`apps/leads/services/cache.py`:
```python
"""Thin helper over the ScrapeCache model — upsert, TTL-aware get."""
import hashlib
from datetime import timedelta
from typing import Any

from django.utils import timezone

from apps.leads.models import ScrapeCache

DEFAULT_TTL_SECONDS = 86400  # 24h


def _key(provider: str, url_or_query: str) -> str:
    return hashlib.sha256(f"{provider}:{url_or_query}".encode()).hexdigest()


def cache_get(provider: str, url_or_query: str) -> Any | None:
    key = _key(provider, url_or_query)
    try:
        row = ScrapeCache.objects.get(cache_key=key)
    except ScrapeCache.DoesNotExist:
        return None
    age = timezone.now() - row.fetched_at
    if age > timedelta(seconds=row.ttl_seconds):
        return None
    return row.payload_json


def cache_set(
    provider: str, url_or_query: str, payload: Any, *, ttl_seconds: int = DEFAULT_TTL_SECONDS,
) -> None:
    key = _key(provider, url_or_query)
    ScrapeCache.objects.update_or_create(
        cache_key=key,
        defaults={
            "provider": provider,
            "payload_json": payload,
            "fetched_at": timezone.now(),
            "ttl_seconds": ttl_seconds,
        },
    )
```

- [ ] **Step 4: Tests pass**

Run: `pytest apps/leads/tests/test_cache.py -v` → 4 passed.

- [ ] **Step 5: Commit**

```bash
git add nandeddoctors-ai-backend/apps/leads/services/ \
        nandeddoctors-ai-backend/apps/leads/tests/test_cache.py
git commit -m "feat(leads): ScrapeCache helper (hashed key, TTL)"
```

---

## Task 7: Rate limiter (`services/rate_limit.py`)

**Files:**
- Create: `nandeddoctors-ai-backend/apps/leads/services/rate_limit.py`
- Create: `nandeddoctors-ai-backend/apps/leads/tests/test_rate_limit.py`

- [ ] **Step 1: Write failing test**

```python
# apps/leads/tests/test_rate_limit.py
import time

from apps.leads.services.rate_limit import TokenBucket


def test_bucket_allows_burst_up_to_capacity():
    bucket = TokenBucket(rate_per_sec=1.0, capacity=3)
    assert bucket.try_acquire()
    assert bucket.try_acquire()
    assert bucket.try_acquire()
    assert not bucket.try_acquire()


def test_bucket_refills_over_time():
    bucket = TokenBucket(rate_per_sec=10.0, capacity=1)
    assert bucket.try_acquire()
    assert not bucket.try_acquire()
    time.sleep(0.2)
    assert bucket.try_acquire()


def test_wait_blocks_until_available():
    bucket = TokenBucket(rate_per_sec=20.0, capacity=1)
    bucket.try_acquire()
    t0 = time.monotonic()
    bucket.wait()
    elapsed = time.monotonic() - t0
    assert elapsed >= 0.03  # ~50ms budget, allow jitter
```

- [ ] **Step 2: Run, confirm failure**

Run: `pytest apps/leads/tests/test_rate_limit.py -v` → FAIL.

- [ ] **Step 3: Implement**

`apps/leads/services/rate_limit.py`:
```python
"""Simple in-process token bucket. Per-provider instances live as module globals."""
import threading
import time


class TokenBucket:
    def __init__(self, rate_per_sec: float, capacity: int) -> None:
        self.rate = rate_per_sec
        self.capacity = capacity
        self._tokens = float(capacity)
        self._last = time.monotonic()
        self._lock = threading.Lock()

    def _refill(self) -> None:
        now = time.monotonic()
        delta = now - self._last
        self._tokens = min(self.capacity, self._tokens + delta * self.rate)
        self._last = now

    def try_acquire(self) -> bool:
        with self._lock:
            self._refill()
            if self._tokens >= 1.0:
                self._tokens -= 1.0
                return True
            return False

    def wait(self) -> None:
        while not self.try_acquire():
            time.sleep(1.0 / max(self.rate, 0.1))


# Per-provider singletons. Tune rates as limits are discovered in Day 2.
BUCKETS: dict[str, TokenBucket] = {
    "tavily": TokenBucket(rate_per_sec=2.0, capacity=5),
    "exa": TokenBucket(rate_per_sec=1.0, capacity=3),
    "firecrawl": TokenBucket(rate_per_sec=1.0, capacity=3),
    "apify": TokenBucket(rate_per_sec=0.5, capacity=2),
}
```

- [ ] **Step 4: Tests pass**

Run: `pytest apps/leads/tests/test_rate_limit.py -v` → 3 passed.

- [ ] **Step 5: Commit**

```bash
git add nandeddoctors-ai-backend/apps/leads/services/rate_limit.py \
        nandeddoctors-ai-backend/apps/leads/tests/test_rate_limit.py
git commit -m "feat(leads): per-provider token-bucket rate limiter"
```

---

## Task 8: Tavily client (`services/tavily.py`)

**Files:**
- Create: `nandeddoctors-ai-backend/apps/leads/services/tavily.py`
- Create: `nandeddoctors-ai-backend/apps/leads/tests/test_tavily.py`

- [ ] **Step 1: Write failing test**

```python
# apps/leads/tests/test_tavily.py
import httpx
import pytest
import respx

from apps.leads.services.tavily import tavily_search


@pytest.mark.django_db
@respx.mock
def test_tavily_search_returns_parsed_results(settings):
    settings.TAVILY_API_KEY = "test-key"
    route = respx.post("https://api.tavily.com/search").mock(
        return_value=httpx.Response(200, json={
            "results": [{"title": "Dr A", "url": "https://ex.com", "content": "..."}]
        })
    )
    out = tavily_search("dermatologist in Nanded", max_results=5)
    assert route.called
    assert out[0]["title"] == "Dr A"


@pytest.mark.django_db
@respx.mock
def test_tavily_search_uses_cache_on_second_call(settings):
    settings.TAVILY_API_KEY = "test-key"
    route = respx.post("https://api.tavily.com/search").mock(
        return_value=httpx.Response(200, json={"results": [{"title": "X"}]})
    )
    tavily_search("q", max_results=3)
    tavily_search("q", max_results=3)
    assert route.call_count == 1
```

- [ ] **Step 2: Run, confirm failure**

Run: `pytest apps/leads/tests/test_tavily.py -v` → FAIL.

- [ ] **Step 3: Implement**

`apps/leads/services/tavily.py`:
```python
"""Tavily web-search client with caching + rate limiting."""
import os
from typing import Any

import httpx
from django.conf import settings

from apps.leads.services.cache import cache_get, cache_set
from apps.leads.services.rate_limit import BUCKETS

TAVILY_ENDPOINT = "https://api.tavily.com/search"


def _api_key() -> str:
    key = getattr(settings, "TAVILY_API_KEY", None) or os.environ.get("TAVILY_API_KEY")
    if not key:
        raise RuntimeError("TAVILY_API_KEY not configured")
    return key


def tavily_search(query: str, *, max_results: int = 10) -> list[dict[str, Any]]:
    """Run a Tavily search; return list of {title, url, content} dicts."""
    cache_q = f"{query}|max={max_results}"
    hit = cache_get("tavily", cache_q)
    if hit is not None:
        return hit.get("results", [])

    BUCKETS["tavily"].wait()
    resp = httpx.post(
        TAVILY_ENDPOINT,
        json={
            "api_key": _api_key(),
            "query": query,
            "max_results": max_results,
            "search_depth": "basic",
        },
        timeout=30,
    )
    resp.raise_for_status()
    payload = resp.json()
    cache_set("tavily", cache_q, payload)
    return payload.get("results", [])
```

- [ ] **Step 4: Tests pass**

Run: `pytest apps/leads/tests/test_tavily.py -v` → 2 passed.

- [ ] **Step 5: Commit**

```bash
git add nandeddoctors-ai-backend/apps/leads/services/tavily.py \
        nandeddoctors-ai-backend/apps/leads/tests/test_tavily.py
git commit -m "feat(leads): Tavily search client (cached, rate-limited)"
```

---

## Task 9: Exa client (`services/exa.py`)

**Files:**
- Create: `nandeddoctors-ai-backend/apps/leads/services/exa.py`
- Create: `nandeddoctors-ai-backend/apps/leads/tests/test_exa.py`

Follows the same pattern as Task 8. Endpoint: `https://api.exa.ai/search`. Auth via `x-api-key` header. Request body: `{"query": ..., "type": "neural", "numResults": N}`.

- [ ] **Step 1: Write failing test**

```python
# apps/leads/tests/test_exa.py
import httpx, pytest, respx

from apps.leads.services.exa import exa_search


@pytest.mark.django_db
@respx.mock
def test_exa_search_parses_results(settings):
    settings.EXA_API_KEY = "k"
    respx.post("https://api.exa.ai/search").mock(
        return_value=httpx.Response(200, json={"results": [{"title": "T", "url": "u"}]})
    )
    assert exa_search("ophthalmologist Nanded email")[0]["url"] == "u"
```

- [ ] **Step 2: Implement**

`apps/leads/services/exa.py`:
```python
"""Exa neural-search client."""
import os
from typing import Any

import httpx
from django.conf import settings

from apps.leads.services.cache import cache_get, cache_set
from apps.leads.services.rate_limit import BUCKETS

EXA_ENDPOINT = "https://api.exa.ai/search"


def _api_key() -> str:
    key = getattr(settings, "EXA_API_KEY", None) or os.environ.get("EXA_API_KEY")
    if not key:
        raise RuntimeError("EXA_API_KEY not configured")
    return key


def exa_search(query: str, *, num_results: int = 10) -> list[dict[str, Any]]:
    cache_q = f"{query}|num={num_results}"
    hit = cache_get("exa", cache_q)
    if hit is not None:
        return hit.get("results", [])
    BUCKETS["exa"].wait()
    resp = httpx.post(
        EXA_ENDPOINT,
        headers={"x-api-key": _api_key(), "Content-Type": "application/json"},
        json={"query": query, "type": "neural", "numResults": num_results},
        timeout=30,
    )
    resp.raise_for_status()
    payload = resp.json()
    cache_set("exa", cache_q, payload)
    return payload.get("results", [])
```

- [ ] **Step 3: Tests pass + commit**

Run: `pytest apps/leads/tests/test_exa.py -v`

```bash
git add nandeddoctors-ai-backend/apps/leads/services/exa.py \
        nandeddoctors-ai-backend/apps/leads/tests/test_exa.py
git commit -m "feat(leads): Exa neural-search client"
```

---

## Task 10: Firecrawl client (`services/firecrawl.py`)

Same structural pattern. Endpoint: `https://api.firecrawl.dev/v1/scrape`. Auth: `Authorization: Bearer <key>`. Body: `{"url": "...", "formats": ["markdown"]}`.

- [ ] **Step 1: Test**

```python
# apps/leads/tests/test_firecrawl.py
import httpx, pytest, respx

from apps.leads.services.firecrawl import firecrawl_scrape


@pytest.mark.django_db
@respx.mock
def test_firecrawl_returns_markdown(settings):
    settings.FIRECRAWL_API_KEY = "k"
    respx.post("https://api.firecrawl.dev/v1/scrape").mock(
        return_value=httpx.Response(200, json={"data": {"markdown": "# Dr A\nPhone 999"}})
    )
    md = firecrawl_scrape("https://clinic.example")
    assert "Dr A" in md
```

- [ ] **Step 2: Implement**

`apps/leads/services/firecrawl.py`:
```python
import os
import httpx
from django.conf import settings
from apps.leads.services.cache import cache_get, cache_set
from apps.leads.services.rate_limit import BUCKETS

FIRECRAWL_ENDPOINT = "https://api.firecrawl.dev/v1/scrape"


def _api_key() -> str:
    k = getattr(settings, "FIRECRAWL_API_KEY", None) or os.environ.get("FIRECRAWL_API_KEY")
    if not k:
        raise RuntimeError("FIRECRAWL_API_KEY not configured")
    return k


def firecrawl_scrape(url: str) -> str:
    hit = cache_get("firecrawl", url)
    if hit is not None:
        return hit.get("data", {}).get("markdown", "")
    BUCKETS["firecrawl"].wait()
    resp = httpx.post(
        FIRECRAWL_ENDPOINT,
        headers={"Authorization": f"Bearer {_api_key()}", "Content-Type": "application/json"},
        json={"url": url, "formats": ["markdown"]},
        timeout=60,
    )
    resp.raise_for_status()
    payload = resp.json()
    cache_set("firecrawl", url, payload)
    return payload.get("data", {}).get("markdown", "")
```

- [ ] **Step 3: Tests pass + commit**

```bash
git add nandeddoctors-ai-backend/apps/leads/services/firecrawl.py \
        nandeddoctors-ai-backend/apps/leads/tests/test_firecrawl.py
git commit -m "feat(leads): Firecrawl single-page scrape client"
```

---

## Task 11: Apify client (`services/apify.py`)

Apify differs — we kick off an **actor run** and poll until done. Endpoints:
- `POST https://api.apify.com/v2/acts/<actor-id>/runs?token=<key>` → starts, returns `{data: {id, ...}}`
- `GET https://api.apify.com/v2/actor-runs/<run-id>?token=<key>` → `{data: {status, defaultDatasetId}}`
- `GET https://api.apify.com/v2/datasets/<dataset-id>/items?token=<key>` → result array

- [ ] **Step 1: Test**

```python
# apps/leads/tests/test_apify.py
import httpx, pytest, respx

from apps.leads.services.apify import run_apify_actor


@pytest.mark.django_db
@respx.mock
def test_run_apify_actor_polls_and_returns_items(settings, monkeypatch):
    settings.APIFY_KEY = "k"
    monkeypatch.setattr("apps.leads.services.apify.POLL_INTERVAL_SEC", 0.01)

    respx.post("https://api.apify.com/v2/acts/actor/runs").mock(
        return_value=httpx.Response(201, json={"data": {"id": "run1"}})
    )
    respx.get("https://api.apify.com/v2/actor-runs/run1").mock(
        return_value=httpx.Response(200, json={
            "data": {"status": "SUCCEEDED", "defaultDatasetId": "ds1"}
        })
    )
    respx.get("https://api.apify.com/v2/datasets/ds1/items").mock(
        return_value=httpx.Response(200, json=[{"name": "Dr A"}, {"name": "Dr B"}])
    )

    items = run_apify_actor("actor", {"input": 1})
    assert len(items) == 2
```

- [ ] **Step 2: Implement**

`apps/leads/services/apify.py`:
```python
"""Apify actor runner: POST run, poll status, pull items. Results cached by input hash."""
import json
import os
import time
from typing import Any

import httpx
from django.conf import settings

from apps.leads.services.cache import cache_get, cache_set
from apps.leads.services.rate_limit import BUCKETS

APIFY_BASE = "https://api.apify.com/v2"
POLL_INTERVAL_SEC = 5.0
POLL_TIMEOUT_SEC = 30 * 60  # 30 minutes


def _token() -> str:
    k = getattr(settings, "APIFY_KEY", None) or os.environ.get("APIFY_KEY")
    if not k:
        raise RuntimeError("APIFY_KEY not configured")
    return k


def run_apify_actor(actor_id: str, run_input: dict[str, Any]) -> list[dict[str, Any]]:
    cache_q = f"{actor_id}:{json.dumps(run_input, sort_keys=True)}"
    hit = cache_get("apify", cache_q)
    if hit is not None:
        return hit

    BUCKETS["apify"].wait()
    start = httpx.post(
        f"{APIFY_BASE}/acts/{actor_id}/runs",
        params={"token": _token()},
        json=run_input,
        timeout=60,
    )
    start.raise_for_status()
    run_id = start.json()["data"]["id"]

    deadline = time.monotonic() + POLL_TIMEOUT_SEC
    dataset_id: str | None = None
    while time.monotonic() < deadline:
        r = httpx.get(
            f"{APIFY_BASE}/actor-runs/{run_id}", params={"token": _token()}, timeout=30,
        )
        r.raise_for_status()
        d = r.json()["data"]
        if d["status"] == "SUCCEEDED":
            dataset_id = d["defaultDatasetId"]
            break
        if d["status"] in ("FAILED", "ABORTED", "TIMED-OUT"):
            raise RuntimeError(f"Apify run {run_id} ended: {d['status']}")
        time.sleep(POLL_INTERVAL_SEC)

    if dataset_id is None:
        raise TimeoutError(f"Apify run {run_id} did not complete within timeout")

    items_r = httpx.get(
        f"{APIFY_BASE}/datasets/{dataset_id}/items", params={"token": _token()}, timeout=60,
    )
    items_r.raise_for_status()
    items = items_r.json()
    cache_set("apify", cache_q, items)
    return items
```

- [ ] **Step 3: Tests pass + commit**

```bash
git add nandeddoctors-ai-backend/apps/leads/services/apify.py \
        nandeddoctors-ai-backend/apps/leads/tests/test_apify.py
git commit -m "feat(leads): Apify actor runner (poll + cache)"
```

---

## Task 12: Report generator (`pipeline/report.py`)

**Files:**
- Create: `nandeddoctors-ai-backend/apps/leads/pipeline/report.py`
- Create: `nandeddoctors-ai-backend/apps/leads/tests/test_report.py`

- [ ] **Step 1: Write failing test**

```python
# apps/leads/tests/test_report.py
import pytest

from apps.leads.models import ContactSignal, Lead, PresenceSignal
from apps.leads.pipeline.report import generate_market_report


@pytest.mark.django_db
def test_report_includes_totals_and_percentages():
    for i in range(3):
        lead = Lead.objects.create(
            full_name=f"Dr {i}", normalized_name=f"d {i}", specialty="Derma",
            specialty_slug="dermatologist", locality="Nanded City", taluka="nanded",
            primary_source="practo", primary_source_url=f"u{i}",
        )
        PresenceSignal.objects.create(lead=lead, kind="website", present=(i == 0))
        PresenceSignal.objects.create(lead=lead, kind="gmb", present=(i < 2))
        if i >= 1:
            ContactSignal.objects.create(
                lead=lead, channel="phone", value=f"+91{i}", source="practo", confidence=0.8,
            )

    md = generate_market_report()
    assert "3" in md  # total
    assert "dermatologist" in md
    assert "%" in md
```

- [ ] **Step 2: Implement**

`apps/leads/pipeline/report.py`:
```python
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
```

- [ ] **Step 3: Tests pass + commit**

```bash
git add nandeddoctors-ai-backend/apps/leads/pipeline/report.py \
        nandeddoctors-ai-backend/apps/leads/tests/test_report.py
git commit -m "feat(leads): markdown market-report generator"
```

---

## Task 13: `census_run` management command

**Files:**
- Create: `nandeddoctors-ai-backend/apps/leads/management/__init__.py` (empty)
- Create: `nandeddoctors-ai-backend/apps/leads/management/commands/__init__.py` (empty)
- Create: `nandeddoctors-ai-backend/apps/leads/management/commands/census_run.py`
- Create: `nandeddoctors-ai-backend/apps/leads/tests/test_census_run.py`

The census command ingests rows from an Apify Google-Maps actor call, normalizes names + specialties, dedups against existing leads in the target taluka, upserts `Lead` rows, and writes a bootstrap `PresenceSignal` per lead based on what the actor returned.

- [ ] **Step 1: Write failing test**

```python
# apps/leads/tests/test_census_run.py
from io import StringIO
from unittest.mock import patch

import pytest
from django.core.management import call_command

from apps.leads.models import Lead, LeadsPipelineRun, PresenceSignal

FIXTURE = [
    {
        "title": "Dr. Asha Rao - Dermatologist",
        "category": "Dermatologist",
        "address": "Nanded City, Nanded",
        "website": "https://asharao.clinic",
        "phone": "+919876543210",
        "url": "https://maps.google.com/?cid=1",
    },
    {
        "title": "Prof. Dr. Asha  Rao",
        "category": "Skin Specialist",
        "address": "Nanded City, Nanded",
        "url": "https://maps.google.com/?cid=2",
    },
    {
        "title": "Dr. B Kumar",
        "category": "ENT",
        "address": "Degloor, Nanded",
        "url": "https://maps.google.com/?cid=3",
    },
]


@pytest.mark.django_db
def test_census_run_dedups_and_upserts():
    with patch(
        "apps.leads.management.commands.census_run.run_apify_actor",
        return_value=FIXTURE,
    ):
        call_command("census_run", "--taluka=nanded", stdout=StringIO())
        # Second call should be idempotent
        call_command("census_run", "--taluka=nanded", stdout=StringIO())

    assert Lead.objects.filter(taluka="nanded").count() == 1
    # Degloor entry should have been skipped because --taluka=nanded filter
    assert not Lead.objects.filter(taluka="degloor").exists()
    lead = Lead.objects.get(taluka="nanded")
    assert lead.specialty_slug == "dermatologist"
    assert PresenceSignal.objects.filter(lead=lead, kind="website", present=True).exists()
    assert LeadsPipelineRun.objects.filter(phase="census", status="ok").count() == 2
```

- [ ] **Step 2: Run, confirm failure**

Run: `pytest apps/leads/tests/test_census_run.py -v` → FAIL.

- [ ] **Step 3: Implement**

`apps/leads/management/commands/census_run.py`:
```python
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
    low = (address or "").lower()
    for slug in VALID_TALUKAS:
        if slug in low:
            return slug
    return None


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

        run = LeadsPipelineRun.objects.create(phase="census", command_args_json=opts)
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
                        (l for l in existing if is_same_doctor(l.normalized_name, l.locality, name, locality)),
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
                        PresenceSignal.objects.update_or_create(
                            lead=lead, kind="website",
                            defaults={"present": bool(website), "url": website or "",
                                      "raw_json": row},
                        )
                        PresenceSignal.objects.update_or_create(
                            lead=lead, kind="gmb",
                            defaults={"present": True, "url": row.get("url", ""),
                                      "review_count": row.get("reviewsCount"),
                                      "rating": row.get("totalScore"),
                                      "raw_json": row},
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
```

- [ ] **Step 4: Tests pass**

Run: `pytest apps/leads/tests/test_census_run.py -v` → passed.

- [ ] **Step 5: Commit**

```bash
git add nandeddoctors-ai-backend/apps/leads/management/ \
        nandeddoctors-ai-backend/apps/leads/tests/test_census_run.py
git commit -m "feat(leads): census_run command (Apify Maps → Lead + PresenceSignal)"
```

---

## Task 14: `presence_run` management command

Enriches `PresenceSignal` for each existing lead: checks website existence (Tavily), scrapes clinic page (Firecrawl), detects Practo/JustDial presence (Tavily site search).

**Files:**
- Create: `nandeddoctors-ai-backend/apps/leads/management/commands/presence_run.py`
- Create: `nandeddoctors-ai-backend/apps/leads/tests/test_presence_run.py`

- [ ] **Step 1: Test**

```python
# apps/leads/tests/test_presence_run.py
from io import StringIO
from unittest.mock import patch

import pytest
from django.core.management import call_command

from apps.leads.models import Lead, PresenceSignal


@pytest.mark.django_db
def test_presence_run_writes_signals_for_each_source():
    lead = Lead.objects.create(
        full_name="Dr X", normalized_name="x", specialty="ENT", specialty_slug="ent",
        locality="Nanded City", taluka="nanded", primary_source="google_maps",
        primary_source_url="u",
    )
    with patch(
        "apps.leads.management.commands.presence_run.tavily_search",
        side_effect=lambda q, **kw: (
            [{"url": "https://practo.com/x"}] if "practo" in q else []
        ),
    ):
        call_command("presence_run", stdout=StringIO())

    assert PresenceSignal.objects.filter(lead=lead, kind="practo", present=True).exists()
    assert PresenceSignal.objects.filter(lead=lead, kind="justdial", present=False).exists()
```

- [ ] **Step 2: Implement**

```python
# apps/leads/management/commands/presence_run.py
from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.leads.models import Lead, LeadsPipelineRun, PresenceSignal
from apps.leads.services.tavily import tavily_search

SITE_CHECKS = [
    ("practo", "site:practo.com"),
    ("justdial", "site:justdial.com"),
    ("facebook", "site:facebook.com"),
]


class Command(BaseCommand):
    help = "Phase 2: enrich PresenceSignal for each lead."

    def handle(self, *args, **opts):
        run = LeadsPipelineRun.objects.create(phase="presence", command_args_json=opts)
        total = Lead.objects.count()
        run.rows_in = total
        written = 0
        try:
            for lead in Lead.objects.all():
                for kind, site_q in SITE_CHECKS:
                    q = f"{site_q} {lead.full_name} {lead.locality}"
                    results = tavily_search(q, max_results=3)
                    matched = next(
                        (r for r in results if site_q.split(":")[1] in r.get("url", "")),
                        None,
                    )
                    PresenceSignal.objects.update_or_create(
                        lead=lead, kind=kind,
                        defaults={
                            "present": bool(matched),
                            "url": (matched or {}).get("url", ""),
                            "raw_json": matched or {},
                        },
                    )
                    written += 1
            run.rows_written = written
            run.status = "ok"
        except Exception as exc:
            run.status = "failed"; run.error = str(exc); raise
        finally:
            run.finished_at = timezone.now(); run.save()
        self.stdout.write(self.style.SUCCESS(f"presence ok: {written} signals"))
```

- [ ] **Step 3: Tests pass + commit**

```bash
git add nandeddoctors-ai-backend/apps/leads/management/commands/presence_run.py \
        nandeddoctors-ai-backend/apps/leads/tests/test_presence_run.py
git commit -m "feat(leads): presence_run (site:practo/justdial/facebook via Tavily)"
```

---

## Task 15: `contact_run` management command

For leads without a `ContactSignal(channel=phone)`, try Firecrawl against their clinic-website URL (if present), then Exa neural search as a fallback. Extract phone/email via regex.

**Files:**
- Create: `nandeddoctors-ai-backend/apps/leads/pipeline/extract.py`
- Create: `nandeddoctors-ai-backend/apps/leads/tests/test_extract.py`
- Create: `nandeddoctors-ai-backend/apps/leads/management/commands/contact_run.py`
- Create: `nandeddoctors-ai-backend/apps/leads/tests/test_contact_run.py`

- [ ] **Step 1: Extract-regex test**

```python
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
```

- [ ] **Step 2: Implement extract**

```python
# apps/leads/pipeline/extract.py
"""Regex-based contact extractor. Returns normalized emails + E.164 phones."""
import re

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
PHONE_RE = re.compile(r"(?:\+?91[\s-]?)?([6-9]\d{9})")  # Indian mobile


def extract_contacts(text: str) -> dict[str, list[str]]:
    if not text:
        return {"emails": [], "phones": []}
    emails = sorted({m.lower() for m in EMAIL_RE.findall(text)})
    phones = sorted({f"+91{m}" for m in PHONE_RE.findall(text)})
    return {"emails": emails, "phones": phones}
```

- [ ] **Step 3: Contact-run test**

```python
# apps/leads/tests/test_contact_run.py
from io import StringIO
from unittest.mock import patch

import pytest
from django.core.management import call_command

from apps.leads.models import ContactSignal, Lead, PresenceSignal


@pytest.mark.django_db
def test_contact_run_extracts_from_clinic_website():
    lead = Lead.objects.create(
        full_name="Dr X", normalized_name="x", specialty="ENT", specialty_slug="ent",
        locality="Nanded City", taluka="nanded", primary_source="google_maps",
        primary_source_url="u",
    )
    PresenceSignal.objects.create(
        lead=lead, kind="website", present=True, url="https://x.clinic",
    )
    md = "Call +91 98765 43210, email dr@x.clinic."
    with patch(
        "apps.leads.management.commands.contact_run.firecrawl_scrape",
        return_value=md,
    ):
        call_command("contact_run", stdout=StringIO())

    assert ContactSignal.objects.filter(
        lead=lead, channel="phone", value="+919876543210").exists()
    assert ContactSignal.objects.filter(
        lead=lead, channel="email", value="dr@x.clinic").exists()
```

- [ ] **Step 4: Implement contact_run**

```python
# apps/leads/management/commands/contact_run.py
from decimal import Decimal

from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.leads.models import ContactSignal, Lead, LeadsPipelineRun, PresenceSignal
from apps.leads.pipeline.extract import extract_contacts
from apps.leads.services.firecrawl import firecrawl_scrape


class Command(BaseCommand):
    help = "Phase 3: enrich ContactSignal by scraping known clinic websites."

    def handle(self, *args, **opts):
        run = LeadsPipelineRun.objects.create(phase="contact", command_args_json=opts)
        written = 0
        total = 0
        try:
            leads_with_site = Lead.objects.filter(
                presence_signals__kind="website",
                presence_signals__present=True,
            ).distinct()
            total = leads_with_site.count()
            run.rows_in = total

            for lead in leads_with_site:
                site = PresenceSignal.objects.filter(lead=lead, kind="website").first()
                if not site or not site.url:
                    continue
                md = firecrawl_scrape(site.url)
                out = extract_contacts(md)
                for phone in out["phones"]:
                    _, created = ContactSignal.objects.update_or_create(
                        lead=lead, channel="phone", value=phone,
                        defaults={"source": "clinic_website", "confidence": Decimal("0.90")},
                    )
                    if created:
                        written += 1
                for email in out["emails"]:
                    _, created = ContactSignal.objects.update_or_create(
                        lead=lead, channel="email", value=email,
                        defaults={"source": "clinic_website", "confidence": Decimal("0.90")},
                    )
                    if created:
                        written += 1
            run.rows_written = written
            run.status = "ok"
        except Exception as exc:
            run.status = "failed"; run.error = str(exc); raise
        finally:
            run.finished_at = timezone.now(); run.save()
        self.stdout.write(self.style.SUCCESS(f"contact ok: {written} new signals"))
```

- [ ] **Step 5: Tests pass + commit**

```bash
git add nandeddoctors-ai-backend/apps/leads/pipeline/extract.py \
        nandeddoctors-ai-backend/apps/leads/management/commands/contact_run.py \
        nandeddoctors-ai-backend/apps/leads/tests/test_extract.py \
        nandeddoctors-ai-backend/apps/leads/tests/test_contact_run.py
git commit -m "feat(leads): contact_run (Firecrawl clinic sites → regex extract)"
```

---

## Task 16: `score_run` management command

**Files:**
- Create: `nandeddoctors-ai-backend/apps/leads/management/commands/score_run.py`
- Create: `nandeddoctors-ai-backend/apps/leads/tests/test_score_run.py`

- [ ] **Step 1: Test**

```python
# apps/leads/tests/test_score_run.py
from io import StringIO

import pytest
from django.core.management import call_command

from apps.leads.models import ContactSignal, Lead, LeadScore, PresenceSignal


@pytest.mark.django_db
def test_score_run_writes_scores_for_all_leads():
    lead = Lead.objects.create(
        full_name="Dr X", normalized_name="x", specialty="Derma",
        specialty_slug="dermatologist", locality="Nanded City", taluka="nanded",
        primary_source="google_maps", primary_source_url="u",
    )
    PresenceSignal.objects.create(lead=lead, kind="website", present=False)
    ContactSignal.objects.create(
        lead=lead, channel="phone", value="+919876543210", source="practo", confidence=0.8,
    )

    call_command("score_run", stdout=StringIO())
    score = LeadScore.objects.get(lead=lead)
    assert score.fit_score > 0
```

- [ ] **Step 2: Implement**

```python
# apps/leads/management/commands/score_run.py
from decimal import Decimal

from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.leads.models import ContactSignal, Lead, LeadScore, LeadsPipelineRun, PresenceSignal
from apps.leads.pipeline.scoring import (
    compute_fit_score, presence_gap, reachability_score, specialty_weight,
)


def _presence(lead: Lead, kind: str, *, min_reviews: int | None = None) -> bool:
    qs = PresenceSignal.objects.filter(lead=lead, kind=kind, present=True)
    if min_reviews is not None:
        qs = qs.filter(review_count__gte=min_reviews)
    return qs.exists()


class Command(BaseCommand):
    help = "Phase 4: (re)compute LeadScore for every lead."

    def handle(self, *args, **opts):
        run = LeadsPipelineRun.objects.create(phase="score", command_args_json=opts)
        written = 0
        try:
            total = Lead.objects.count()
            run.rows_in = total
            for lead in Lead.objects.all():
                has_phone = ContactSignal.objects.filter(lead=lead, channel="phone").exists()
                has_email = ContactSignal.objects.filter(lead=lead, channel="email").exists()
                has_website = _presence(lead, "website")
                has_gmb = _presence(lead, "gmb")
                has_booking = PresenceSignal.objects.filter(
                    lead=lead, booking_available=True).exists()
                has_practo_50 = _presence(lead, "practo", min_reviews=50)

                fit = compute_fit_score(
                    specialty_slug=lead.specialty_slug,
                    has_website=has_website, has_gmb=has_gmb,
                    has_booking=has_booking, has_practo_50plus=has_practo_50,
                    has_phone=has_phone, has_email=has_email,
                )
                LeadScore.objects.update_or_create(
                    lead=lead,
                    defaults={
                        "specialty_weight": specialty_weight(lead.specialty_slug),
                        "presence_gap": presence_gap(
                            has_website, has_gmb, has_booking, has_practo_50),
                        "reachability": reachability_score(has_phone, has_email),
                        "fit_score": fit,
                    },
                )
                written += 1
            run.rows_written = written
            run.status = "ok"
        except Exception as exc:
            run.status = "failed"; run.error = str(exc); raise
        finally:
            run.finished_at = timezone.now(); run.save()
        self.stdout.write(self.style.SUCCESS(f"score ok: {written} scores"))
```

- [ ] **Step 3: Tests pass + commit**

```bash
git add nandeddoctors-ai-backend/apps/leads/management/commands/score_run.py \
        nandeddoctors-ai-backend/apps/leads/tests/test_score_run.py
git commit -m "feat(leads): score_run (upsert LeadScore from presence + contact)"
```

---

## Task 17: `report_run` management command

**Files:**
- Create: `nandeddoctors-ai-backend/apps/leads/management/commands/report_run.py`
- Create: `nandeddoctors-ai-backend/apps/leads/tests/test_report_run.py`

- [ ] **Step 1: Test**

```python
# apps/leads/tests/test_report_run.py
from io import StringIO
from pathlib import Path

import pytest
from django.core.management import call_command

from apps.leads.models import Lead


@pytest.mark.django_db
def test_report_run_writes_markdown_file(tmp_path, settings):
    settings.LEADS_REPORTS_DIR = str(tmp_path)
    Lead.objects.create(
        full_name="Dr A", normalized_name="a", specialty="Derma",
        specialty_slug="dermatologist", locality="Nanded City", taluka="nanded",
        primary_source="google_maps", primary_source_url="u",
    )
    call_command("report_run", stdout=StringIO())
    files = list(Path(tmp_path).glob("*.md"))
    assert len(files) == 1
    assert "Nanded District Lead Report" in files[0].read_text()
```

- [ ] **Step 2: Implement**

```python
# apps/leads/management/commands/report_run.py
from datetime import date
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.leads.models import LeadsPipelineRun
from apps.leads.pipeline.report import generate_market_report


class Command(BaseCommand):
    help = "Phase 5: emit market-report markdown to LEADS_REPORTS_DIR."

    def handle(self, *args, **opts):
        run = LeadsPipelineRun.objects.create(phase="report", command_args_json=opts)
        try:
            content = generate_market_report()
            out_dir = Path(
                getattr(settings, "LEADS_REPORTS_DIR", "docs/leads/reports")
            )
            out_dir.mkdir(parents=True, exist_ok=True)
            path = out_dir / f"{date.today().isoformat()}-nanded-district.md"
            path.write_text(content)
            run.rows_written = 1
            run.status = "ok"
            self.stdout.write(self.style.SUCCESS(f"report written: {path}"))
        except Exception as exc:
            run.status = "failed"; run.error = str(exc); raise
        finally:
            run.finished_at = timezone.now(); run.save()
```

- [ ] **Step 3: Tests pass + commit**

```bash
git add nandeddoctors-ai-backend/apps/leads/management/commands/report_run.py \
        nandeddoctors-ai-backend/apps/leads/tests/test_report_run.py
git commit -m "feat(leads): report_run (writes market-report markdown)"
```

---

## Task 18: `leads_erase` management command (DPDP)

**Files:**
- Create: `nandeddoctors-ai-backend/apps/leads/management/commands/leads_erase.py`
- Create: `nandeddoctors-ai-backend/apps/leads/tests/test_leads_erase.py`

- [ ] **Step 1: Test**

```python
# apps/leads/tests/test_leads_erase.py
from io import StringIO

import pytest
from django.core.management import call_command

from apps.leads.models import ContactSignal, Lead


@pytest.mark.django_db
def test_erase_removes_contacts_and_anonymizes_lead():
    lead = Lead.objects.create(
        full_name="Dr A", normalized_name="a", specialty="Derma",
        specialty_slug="dermatologist", locality="Nanded City", taluka="nanded",
        primary_source="google_maps", primary_source_url="u",
        raw_json={"some": "pii"},
    )
    ContactSignal.objects.create(
        lead=lead, channel="phone", value="+919876543210",
        source="practo", confidence=0.8,
    )

    call_command("leads_erase", f"--lead-id={lead.id}", stdout=StringIO())

    lead.refresh_from_db()
    assert lead.full_name == "REDACTED"
    assert lead.raw_json == {}
    assert lead.erasure_requested_at is not None
    assert ContactSignal.objects.filter(lead=lead).count() == 0
```

- [ ] **Step 2: Implement**

```python
# apps/leads/management/commands/leads_erase.py
from django.core.management.base import BaseCommand
from django.utils import timezone

from apps.leads.models import ContactSignal, Lead, LeadsPipelineRun


class Command(BaseCommand):
    help = "DPDP erasure: hard-delete contacts, anonymize lead."

    def add_arguments(self, parser) -> None:
        parser.add_argument("--lead-id", required=True)

    def handle(self, *args, **opts):
        run = LeadsPipelineRun.objects.create(phase="erase", command_args_json=opts)
        try:
            lead = Lead.objects.get(id=opts["lead_id"])
            ContactSignal.objects.filter(lead=lead).delete()
            lead.full_name = "REDACTED"
            lead.normalized_name = f"redacted-{lead.id}"
            lead.notes = ""
            lead.raw_json = {}
            lead.erasure_requested_at = timezone.now()
            lead.save()
            run.rows_written = 1
            run.status = "ok"
            self.stdout.write(self.style.SUCCESS(f"erased {lead.id}"))
        except Exception as exc:
            run.status = "failed"; run.error = str(exc); raise
        finally:
            run.finished_at = timezone.now(); run.save()
```

- [ ] **Step 3: Tests pass + commit**

```bash
git add nandeddoctors-ai-backend/apps/leads/management/commands/leads_erase.py \
        nandeddoctors-ai-backend/apps/leads/tests/test_leads_erase.py
git commit -m "feat(leads): leads_erase (DPDP erasure command)"
```

---

## Task 19: Admin registration

**Files:**
- Modify: `nandeddoctors-ai-backend/apps/leads/admin.py`

- [ ] **Step 1: Register**

Replace `admin.py`:
```python
from django.contrib import admin

from apps.leads.models import (
    ContactSignal, Lead, LeadScore, LeadsPipelineRun, PresenceSignal, ScrapeCache,
)


@admin.register(Lead)
class LeadAdmin(admin.ModelAdmin):
    list_display = ("full_name", "specialty_slug", "taluka", "status", "updated_at")
    list_filter = ("status", "taluka", "specialty_slug")
    search_fields = ("full_name", "normalized_name", "locality")


@admin.register(LeadScore)
class LeadScoreAdmin(admin.ModelAdmin):
    list_display = ("lead", "fit_score", "specialty_weight", "presence_gap", "reachability")
    ordering = ("-fit_score",)


admin.site.register(PresenceSignal)
admin.site.register(ContactSignal)
admin.site.register(LeadsPipelineRun)
admin.site.register(ScrapeCache)
```

- [ ] **Step 2: Sanity check**

Run: `cd nandeddoctors-ai-backend && python manage.py check`
Expected: no issues.

- [ ] **Step 3: Commit**

```bash
git add nandeddoctors-ai-backend/apps/leads/admin.py
git commit -m "feat(leads): admin registration (Lead + Score + signals)"
```

---

## Task 20: End-to-end pipeline test

**Files:**
- Create: `nandeddoctors-ai-backend/apps/leads/tests/test_pipeline_e2e.py`

This test runs census → presence → contact → score → report with all external APIs mocked, asserting the final state is deterministic.

- [ ] **Step 1: Write test**

```python
# apps/leads/tests/test_pipeline_e2e.py
from io import StringIO
from pathlib import Path
from unittest.mock import patch

import pytest
from django.core.management import call_command

from apps.leads.models import Lead, LeadScore

APIFY_FIXTURE = [
    {
        "title": "Dr. Asha Rao - Dermatologist",
        "category": "Dermatologist",
        "address": "Nanded City, Nanded",
        "website": "https://asharao.clinic",
        "url": "https://maps.google.com/?cid=1",
        "reviewsCount": 80, "totalScore": 4.6,
    },
    {
        "title": "Dr. B Kumar",
        "category": "ENT",
        "address": "Nanded City, Nanded",
        "website": "",
        "url": "https://maps.google.com/?cid=2",
        "reviewsCount": 5,
    },
]


@pytest.mark.django_db
def test_full_pipeline_produces_ranked_scores(tmp_path, settings):
    settings.LEADS_REPORTS_DIR = str(tmp_path)

    with patch(
        "apps.leads.management.commands.census_run.run_apify_actor",
        return_value=APIFY_FIXTURE,
    ), patch(
        "apps.leads.management.commands.presence_run.tavily_search",
        return_value=[],
    ), patch(
        "apps.leads.management.commands.contact_run.firecrawl_scrape",
        return_value="Call +91 98765 43210, email dr@clinic.in",
    ):
        call_command("census_run", "--taluka=nanded", stdout=StringIO())
        call_command("presence_run", stdout=StringIO())
        call_command("contact_run", stdout=StringIO())
        call_command("score_run", stdout=StringIO())
        call_command("report_run", stdout=StringIO())

    assert Lead.objects.count() == 2
    derma = Lead.objects.get(specialty_slug="dermatologist")
    ent = Lead.objects.get(specialty_slug="ent")
    # Both leads should score > 0. Derma (1.0 weight) > ENT (0.9 weight)
    assert LeadScore.objects.get(lead=derma).fit_score > 0
    assert LeadScore.objects.get(lead=ent).fit_score > 0
    reports = list(Path(tmp_path).glob("*.md"))
    assert len(reports) == 1
```

- [ ] **Step 2: Run**

Run: `pytest apps/leads/tests/test_pipeline_e2e.py -v`
Expected: pass.

- [ ] **Step 3: Commit**

```bash
git add nandeddoctors-ai-backend/apps/leads/tests/test_pipeline_e2e.py
git commit -m "test(leads): end-to-end pipeline deterministic smoke"
```

---

## Task 21: Five Claude Code agent files

**Files:**
- Create: `.claude/agents/lead-census-agent.md`
- Create: `.claude/agents/digital-presence-agent.md`
- Create: `.claude/agents/contact-enrichment-agent.md`
- Create: `.claude/agents/lead-ranker-agent.md`
- Create: `.claude/agents/market-report-agent.md`

Each agent follows the pattern in existing `.claude/agents/*.md` (name, description, tools, body).

- [ ] **Step 1: `lead-census-agent.md`**

```markdown
---
name: lead-census-agent
description: Phase 1 of the lead-gen pipeline. Enumerates doctors in a Nanded-district taluka via Apify Google-Maps actor; upserts Lead rows and bootstrap PresenceSignal. Invoke via `python manage.py census_run --taluka=<slug>` or dispatch this agent with a taluka arg.
tools: Read, Bash, Grep, Glob
---

You are the **census agent**. Your single job: populate the `leads` table for one Nanded-district taluka.

## What you do

1. Accept a `--taluka=<slug>` arg (one of: nanded, degloor, kinwat, hadgaon, mukhed, biloli, mudkhed, ardhapur, himayatnagar, bhokar, kandhar, loha, mahur, naigaon, umri).
2. Run `python manage.py census_run --taluka=<slug>` (or `--dry-run` first if unsure).
3. Read the `LeadsPipelineRun` row that was written — report `rows_in`, `rows_written`, and `status` to the operator.
4. Append a short handoff note to `.claude/context/handoff-log.md` summarizing the run.

## What you DO NOT do

- Do not enrich presence signals beyond what the Apify actor returns (website URL, GMB rating). That's `digital-presence-agent`'s job.
- Do not try to find phone/email. That's `contact-enrichment-agent`'s job.
- Do not score leads. That's `lead-ranker-agent`'s job.
- Do not call APIs directly — only via the management command.

## Budget guard

Before running, check `LeadsPipelineRun` history for this taluka. If the most recent `census` run was within 24h and had `status=ok`, refuse to re-run without explicit `--force` — ScrapeCache will skip the Apify call but the operator should know.

## Output contract

Return a short markdown summary:
- Taluka: <slug>
- Rows in: <N>
- Rows written: <N>
- Dedupes: <N rows merged into existing leads>
- Duration: <seconds>
- Any exceptions: <text or "none">
```

- [ ] **Step 2: `digital-presence-agent.md`**

```markdown
---
name: digital-presence-agent
description: Phase 2 of the lead-gen pipeline. For every lead already in the `leads` table, enriches its PresenceSignal rows (Practo, JustDial, Facebook, Instagram presence) via Tavily site-restricted search. Never writes to ContactSignal.
tools: Read, Bash, Grep, Glob
---

You are the **digital-presence agent**. You run AFTER `lead-census-agent` has populated at least one taluka.

## What you do

1. Invoke `python manage.py presence_run` (optional `--taluka=<slug>` to scope).
2. The command runs Tavily site:practo.com / site:justdial.com / site:facebook.com queries per lead.
3. Read the resulting `LeadsPipelineRun` and report counts + any per-provider errors.

## What you DO NOT do

- Do not scrape clinic websites for phone/email (that's `contact-enrichment-agent`).
- Do not compute scores (that's `lead-ranker-agent`).
- Do not mutate `Lead` rows. You only touch `PresenceSignal`.

## Output contract

- Leads processed: <N>
- Practo hits: <N>
- JustDial hits: <N>
- Facebook hits: <N>
- Tavily calls (new + cached): <n+n>
- Estimated cost: <usd>
```

- [ ] **Step 3: `contact-enrichment-agent.md`**

```markdown
---
name: contact-enrichment-agent
description: Phase 3 of the lead-gen pipeline. For leads with a known clinic website, scrapes the site via Firecrawl and extracts phone/email via regex; writes ContactSignal rows with provenance + confidence. Respects DPDP minimization.
tools: Read, Bash, Grep, Glob
---

You are the **contact-enrichment agent**. You run AFTER `digital-presence-agent`.

## What you do

1. Invoke `python manage.py contact_run`.
2. The command scrapes every lead that has `PresenceSignal(kind=website, present=True)` and extracts contacts.
3. Report written counts and any scrape failures per-domain.

## What you DO NOT do

- Do not guess phone numbers. Only extract what the regex finds.
- Do not mark a contact as `confidence > 0.9` unless it came from the clinic's own website.
- Do not ignore robots.txt — Firecrawl respects it by default; do not override.
- Do not write to Facebook-sourced contacts in MVP (high false-positive rate on personal accounts).

## Output contract

- Clinic sites scraped: <N>
- New phones: <N>  New emails: <N>
- Firecrawl calls (new + cached): <n+n>
- Domains that 4xx'd: <list>
```

- [ ] **Step 4: `lead-ranker-agent.md`**

```markdown
---
name: lead-ranker-agent
description: Phase 4 of the lead-gen pipeline. Pure-Python scoring — no external APIs. Reads presence + contact signals, writes LeadScore rows with fit_score. Deterministic and idempotent.
tools: Read, Bash
---

You are the **ranker agent**. You run AFTER `contact-enrichment-agent`.

## What you do

1. Invoke `python manage.py score_run`.
2. Report top-20 lead names + fit_scores to stdout as a markdown table.
3. Optionally export a CSV of top-N to `docs/leads/exports/<date>-top-<N>.csv` if asked.

## What you DO NOT do

- Do not change the scoring formula. If a weight needs tuning, propose a code change — don't edit the score directly.
- Do not delete low-score leads. They stay in the DB so we can re-score as data improves.

## Output contract

- Leads scored: <N>
- Highest fit_score: <value>
- Median fit_score: <value>
- Top-20 markdown table
```

- [ ] **Step 5: `market-report-agent.md`**

```markdown
---
name: market-report-agent
description: Phase 5 of the lead-gen pipeline. Aggregates presence + contact + score stats into a markdown report saved under docs/leads/reports/. No mutations to Lead/Signal tables.
tools: Read, Bash
---

You are the **market-report agent**. You run LAST.

## What you do

1. Invoke `python manage.py report_run`.
2. Read the emitted markdown file and surface the key findings in your reply.
3. Commit the report file to git with message `docs(leads): report <date>`.

## What you DO NOT do

- Do not mutate any Lead data.
- Do not include any PII (phone numbers, emails, individual names) in the aggregated report — only counts and percentages. Per-lead detail lives in Supabase, not in a committed markdown file.

## Output contract

Surface from the report:
- Total doctors
- % without own website
- % without GMB
- Top 3 specialties by count
- Top 3 talukas by count
- Path to the written file
```

- [ ] **Step 6: Verify all 5 files**

Run: `ls .claude/agents/lead-*.md .claude/agents/digital-presence-agent.md .claude/agents/contact-enrichment-agent.md .claude/agents/market-report-agent.md`
Expected: 5 files listed.

- [ ] **Step 7: Commit**

```bash
git add .claude/agents/lead-census-agent.md \
        .claude/agents/digital-presence-agent.md \
        .claude/agents/contact-enrichment-agent.md \
        .claude/agents/lead-ranker-agent.md \
        .claude/agents/market-report-agent.md
git commit -m "feat(agents): 5 lead-gen pipeline sub-agents"
```

---

## Task 22: `/run-lead-pipeline` slash command

**Files:**
- Create: `.claude/commands/run-lead-pipeline.md`

- [ ] **Step 1: Write command**

```markdown
---
description: Run the lead-gen pipeline end-to-end or a single phase. Usage: /run-lead-pipeline [census|presence|contact|score|report|all]
---

# Run Lead-Gen Pipeline

Orchestrates the five-phase lead-gen pipeline for the Nanded-district B2B outreach workflow. Spec: `docs/superpowers/specs/2026-04-19-lead-gen-pipeline-design.md`.

## Usage

- `/run-lead-pipeline all` — full pipeline (census for every taluka + presence + contact + score + report)
- `/run-lead-pipeline all --taluka=nanded` — scoped to one taluka
- `/run-lead-pipeline census --taluka=<slug>` — just phase 1
- `/run-lead-pipeline presence` — just phase 2
- `/run-lead-pipeline contact` — just phase 3
- `/run-lead-pipeline score` — just phase 4
- `/run-lead-pipeline report` — just phase 5

## What you do

Parse the first arg to pick the phase. Then:

- `census` → dispatch `lead-census-agent` with the provided `--taluka`.
- `presence` → dispatch `digital-presence-agent`.
- `contact` → dispatch `contact-enrichment-agent`.
- `score` → dispatch `lead-ranker-agent`.
- `report` → dispatch `market-report-agent`.
- `all` → run all five in order, stopping on the first failure. If `--taluka` is set, census is scoped to that taluka; the other phases act over the full DB.

After each phase, read the most recent `LeadsPipelineRun` row for that phase and surface `status`, `rows_in`, `rows_written`, `error`.

## Preconditions

- `DJANGO_ENV` is `dev` or `uat` (never `prod` for MVP).
- Local Supabase stack is up (`supabase start`).
- `TAVILY_API_KEY`, `EXA_API_KEY`, `FIRECRAWL_API_KEY`, `APIFY_KEY` are in `nandeddoctors-ai-backend/.env.<env>`.

## Safeguards

- If a phase's last `LeadsPipelineRun` succeeded within 24h, warn and require explicit `--force` to re-run.
- Never run `all` against `DJANGO_ENV=prod`.
```

- [ ] **Step 2: Commit**

```bash
git add .claude/commands/run-lead-pipeline.md
git commit -m "feat(commands): /run-lead-pipeline slash command"
```

---

## Self-review checklist

After running all tasks:

- [ ] Spec §5 (6 models) → Task 2 ✓
- [ ] Spec §6 (scoring) → Task 5 + Task 16 ✓
- [ ] Spec §7 (4 providers) → Tasks 8-11 ✓
- [ ] Spec §7 (cache, rate limit) → Tasks 6, 7 ✓
- [ ] Spec §8 (DPDP erasure) → Task 18 ✓
- [ ] Spec §4.3 (5 agents) → Task 21 ✓
- [ ] Spec §10 (tests) → TDD in every task; E2E in Task 20 ✓
- [ ] Spec §13 (file structure) — all paths covered ✓

## Execution order

Tasks 0 → 22 sequentially. Tasks 8-11 (service clients) can be parallelized once Tasks 6+7 land; everything else must be sequential.

---

**Plan complete.** Next: execute via subagent-driven development (one task per subagent, review between) or inline.
