"""OTP code storage — raw code never persisted, only hashed."""

import uuid

from django.conf import settings
from django.db import models, transaction
from django.utils import timezone

from apps.users.otp_utils import generate_otp_code, hash_otp_code

OTP_TTL_MINUTES = 10
OTP_MAX_ATTEMPTS = 5


def _pepper() -> str:
    return "otp-v1:" + settings.SECRET_KEY


class OtpCode(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    identifier = models.CharField(max_length=255, db_index=True)
    channel = models.CharField(
        max_length=12,
        choices=[("email", "email"), ("whatsapp", "whatsapp")],
    )
    code_hash = models.CharField(max_length=128)
    expires_at = models.DateTimeField()
    consumed_at = models.DateTimeField(null=True, blank=True)
    attempts = models.PositiveSmallIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    # Populated only when returned by create_for(); NEVER persisted.
    raw_code: str = ""

    class Meta:
        indexes = [models.Index(fields=["identifier", "expires_at"])]

    def __str__(self):
        return f"OtpCode({self.identifier}, {self.channel}, exp={self.expires_at:%H:%M})"

    @classmethod
    def create_for(cls, identifier: str, *, channel: str, pepper: str | None = None):
        code = generate_otp_code()
        pepper_val = pepper or _pepper()
        obj = cls.objects.create(
            identifier=identifier,
            channel=channel,
            code_hash=hash_otp_code(code, pepper=pepper_val),
            expires_at=timezone.now() + timezone.timedelta(minutes=OTP_TTL_MINUTES),
        )
        obj.raw_code = code
        return obj

    def verify(self, candidate: str, *, pepper: str | None = None) -> bool:
        pepper_val = pepper or _pepper()
        if self.consumed_at is not None:
            return False
        if self.expires_at <= timezone.now():
            return False
        if self.attempts >= OTP_MAX_ATTEMPTS:
            return False

        expected = hash_otp_code(candidate, pepper=pepper_val)
        if expected != self.code_hash:
            with transaction.atomic():
                type(self).objects.filter(pk=self.pk).update(
                    attempts=models.F("attempts") + 1
                )
            return False

        with transaction.atomic():
            type(self).objects.filter(pk=self.pk, consumed_at__isnull=True).update(
                consumed_at=timezone.now()
            )
        return True
