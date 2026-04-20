import uuid

from django.conf import settings
from django.db import models
from django.utils import timezone


class Specialty(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    slug = models.SlugField(max_length=80, unique=True)
    name_en = models.CharField(max_length=120)
    name_hi = models.CharField(max_length=120, blank=True, default="")
    name_mr = models.CharField(max_length=120, blank=True, default="")
    icon = models.CharField(max_length=50, blank=True, default="")
    sort_order = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["sort_order", "name_en"]
        verbose_name_plural = "Specialties"

    def __str__(self):
        return self.name_en


class Doctor(models.Model):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        PUBLISHED = "published", "Published"
        ARCHIVED = "archived", "Archived"

    class Gender(models.TextChoices):
        MALE = "male", "Male"
        FEMALE = "female", "Female"
        OTHER = "other", "Other"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    slug = models.SlugField(max_length=120, unique=True)
    name = models.CharField(max_length=200)
    gender = models.CharField(max_length=10, choices=Gender.choices, blank=True, default="")
    photo_url = models.URLField(blank=True, default="")
    qualifications = models.CharField(max_length=300, blank=True, default="")
    registration_number = models.CharField(max_length=80, blank=True, default="")
    years_experience = models.PositiveIntegerField(null=True, blank=True)
    languages = models.JSONField(default=list, blank=True)  # ["en","hi","mr"]

    bio_en = models.TextField(blank=True, default="")
    bio_hi = models.TextField(blank=True, default="")
    bio_mr = models.TextField(blank=True, default="")

    fee_min = models.PositiveIntegerField(null=True, blank=True)
    fee_max = models.PositiveIntegerField(null=True, blank=True)

    phone = models.CharField(max_length=20, blank=True, default="")
    whatsapp = models.CharField(max_length=20, blank=True, default="")
    email = models.EmailField(blank=True, default="")
    website = models.URLField(blank=True, default="")

    address_line1 = models.CharField(max_length=200, blank=True, default="")
    area = models.CharField(max_length=80, blank=True, default="")
    city = models.CharField(max_length=80, default="Nanded")
    pincode = models.CharField(max_length=10, blank=True, default="")
    latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)

    status = models.CharField(max_length=12, choices=Status.choices, default=Status.DRAFT)
    featured = models.BooleanField(default=False)

    specialties = models.ManyToManyField(Specialty, related_name="doctors", blank=True)

    # --- self-service profile ownership ---
    owner = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="doctor_profile",
    )
    claim_token = models.UUIDField(null=True, blank=True, unique=True, db_index=True)
    claim_token_expires_at = models.DateTimeField(null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.name

    def set_claim_token(self) -> uuid.UUID:
        """Generate a fresh claim token valid for 14 days. Caller must save()."""
        token = uuid.uuid4()
        self.claim_token = token
        self.claim_token_expires_at = timezone.now() + timezone.timedelta(days=14)
        return token


class Clinic(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    doctor = models.ForeignKey(Doctor, on_delete=models.CASCADE, related_name="clinics")
    name = models.CharField(max_length=200)
    address = models.CharField(max_length=300, blank=True, default="")
    area = models.CharField(max_length=80, blank=True, default="")
    pincode = models.CharField(max_length=10, blank=True, default="")
    phone = models.CharField(max_length=20, blank=True, default="")
    latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    hours = models.JSONField(null=True, blank=True)  # {"mon": "10-13,17-20", ...}
    sort_order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["sort_order"]

    def __str__(self):
        return f"{self.name} ({self.doctor.name})"


class DoctorPhoto(models.Model):
    """Profile photos uploaded directly by the doctor via self-service."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    doctor = models.ForeignKey(Doctor, on_delete=models.CASCADE, related_name="photos")
    image = models.ImageField(upload_to="doctor_photos/")
    is_primary = models.BooleanField(default=False)
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-is_primary", "-uploaded_at"]

    def __str__(self):
        return f"Photo for {self.doctor.name} (primary={self.is_primary})"
