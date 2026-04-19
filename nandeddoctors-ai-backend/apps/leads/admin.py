from django.contrib import admin

from apps.leads.models import (
    ContactSignal,
    Lead,
    LeadScore,
    LeadsPipelineRun,
    PresenceSignal,
    ScrapeCache,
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
