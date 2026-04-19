"""Admin registration for the users app."""

from django.contrib import admin

from .models import PatientProfile


@admin.register(PatientProfile)
class PatientProfileAdmin(admin.ModelAdmin):
    list_display = ("id", "full_name", "preferred_language", "created_at", "deleted_at")
    list_filter = ("preferred_language", "deleted_at")
    search_fields = ("id",)
    readonly_fields = ("id", "created_at")
    # phone_e164 and full_name intentionally excluded from search_fields
    # to prevent staff from searching by PII in the admin list view.
    ordering = ("-created_at",)
