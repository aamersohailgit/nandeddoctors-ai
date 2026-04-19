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
