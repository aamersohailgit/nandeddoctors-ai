"""Engagement app URL configuration."""

from django.urls import path

from apps.engagement.views import WhatsAppWebhookView

urlpatterns = [
    path("whatsapp/", WhatsAppWebhookView.as_view(), name="whatsapp-webhook"),
]
