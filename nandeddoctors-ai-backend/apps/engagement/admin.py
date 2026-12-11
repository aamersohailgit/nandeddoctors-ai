"""Engagement app admin registrations."""

from django.contrib import admin

from apps.engagement.models import WhatsAppMessage


@admin.register(WhatsAppMessage)
class WhatsAppMessageAdmin(admin.ModelAdmin):
    list_display = ("direction", "from_number", "to_number", "body_preview", "created_at")
    list_filter = ("direction",)
    search_fields = ("wa_message_id", "from_number", "to_number")
    readonly_fields = ("wa_message_id", "raw_payload", "created_at")
    ordering = ("-created_at",)

    @admin.display(description="Body")
    def body_preview(self, obj: WhatsAppMessage) -> str:
        return obj.body[:60]
