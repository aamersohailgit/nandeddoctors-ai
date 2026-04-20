"""User profile models — DPDP-compliant patient data ownership."""

import uuid

from django.contrib.auth import get_user_model
from django.db import models
from django.utils.translation import gettext_lazy as _

User = get_user_model()


class PatientProfile(models.Model):
    """Extended profile for patient users.

    Stores DPDP-sensitive fields (phone, name) with soft-delete support so
    that a user's right-to-erasure request can be fulfilled without cascading
    deletes across the full dataset (audit trails are preserved with the FK
    intact but PII overwritten).
    """

    class Language(models.TextChoices):
        ENGLISH = "en", _("English")
        HINDI = "hi", _("Hindi")
        MARATHI = "mr", _("Marathi")

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.OneToOneField(
        User,
        on_delete=models.CASCADE,
        related_name="patient_profile",
    )
    # phone stored in E.164 format, e.g. +919876543210.
    # nullable to support anonymisation (right-to-erasure).
    phone_e164 = models.CharField(
        max_length=20,
        unique=True,
        null=True,
        blank=True,
        verbose_name=_("Phone (E.164)"),
    )
    full_name = models.CharField(max_length=255, verbose_name=_("Full name"))
    preferred_language = models.CharField(
        max_length=2,
        choices=Language.choices,
        default=Language.ENGLISH,
        verbose_name=_("Preferred language"),
    )
    created_at = models.DateTimeField(auto_now_add=True)
    # Soft-delete: set by the DPDP erasure endpoint; NULL means active.
    deleted_at = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name=_("Deleted at"),
        help_text=_("Set when the user exercises their right-to-erasure (DPDP)."),
    )

    class Meta:
        verbose_name = _("Patient profile")
        verbose_name_plural = _("Patient profiles")

    def __str__(self) -> str:
        # Never expose phone in __str__ — it ends up in log lines.
        return f"PatientProfile({self.id})"


# --- appended for OTP auth (spec 2026-04-21) ---
from apps.users.auth_identifiers import AuthIdentifier  # noqa: E402, F401
from apps.users.otp_models import OtpCode  # noqa: E402, F401
