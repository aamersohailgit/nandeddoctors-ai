"""Engagement app models — WhatsApp message persistence."""

from django.db import models


class WhatsAppMessage(models.Model):
    DIRECTION_CHOICES = [
        ("inbound", "Inbound"),
        ("outbound", "Outbound"),
    ]

    wa_message_id = models.CharField(max_length=128, unique=True, db_index=True)
    direction = models.CharField(max_length=16, choices=DIRECTION_CHOICES)
    # Meta message type: text, image, audio, document, button, interactive, ...
    message_type = models.CharField(max_length=32, default="text")
    from_number = models.CharField(max_length=20)
    to_number = models.CharField(max_length=20)
    body = models.TextField(blank=True)
    raw_payload = models.JSONField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.direction} {self.wa_message_id[:16]}..."
