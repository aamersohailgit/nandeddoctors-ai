"""Auth identifier model — links (channel, value) uniquely to a User.

Separate table (rather than fields on User) because Django's stock auth.User
is in use and swapping AUTH_USER_MODEL is a large migration we don't need.
"""

import uuid

from django.conf import settings
from django.db import models


class AuthIdentifier(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="auth_identifiers",
    )
    channel = models.CharField(
        max_length=12,
        choices=[("email", "email"), ("whatsapp", "whatsapp")],
    )
    value = models.CharField(max_length=255)
    verified_at = models.DateTimeField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["channel", "value"], name="uniq_channel_value"
            ),
        ]
        indexes = [models.Index(fields=["channel", "value"])]

    def __str__(self):
        return f"{self.channel}:{self.value}"

    @classmethod
    def resolve_user(cls, *, channel: str, value: str):
        try:
            return cls.objects.select_related("user").get(
                channel=channel, value=value
            ).user
        except cls.DoesNotExist:
            return None
