from django.contrib import admin, messages

from .models import Clinic, Doctor, DoctorPhoto, Specialty


@admin.register(Specialty)
class SpecialtyAdmin(admin.ModelAdmin):
    list_display = ("name_en", "slug", "sort_order")
    search_fields = ("name_en", "name_hi", "name_mr", "slug")
    prepopulated_fields = {"slug": ("name_en",)}
    list_editable = ("sort_order",)


class ClinicInline(admin.TabularInline):
    model = Clinic
    extra = 0


class DoctorPhotoInline(admin.TabularInline):
    model = DoctorPhoto
    extra = 0
    readonly_fields = ("uploaded_at",)


def generate_claim_link(modeladmin, request, queryset):
    """Generate a fresh 14-day claim token for selected doctors."""
    updated = 0
    for doctor in queryset:
        token = doctor.set_claim_token()
        doctor.save(
            update_fields=[
                "claim_token",
                "claim_token_expires_at",
                "updated_at",
            ]
        )
        claim_url = f"/for-doctors/claim/{token}"
        messages.success(
            request,
            f"Claim link for {doctor.name}: {claim_url}  "
            f"(expires {doctor.claim_token_expires_at:%Y-%m-%d})",
        )
        updated += 1

    if updated == 0:
        messages.warning(request, "No doctors were updated.")


generate_claim_link.short_description = (  # type: ignore[attr-defined]
    "Generate claim link (14 days)"
)


class PendingApprovalFilter(admin.SimpleListFilter):
    title = "Approval state"
    parameter_name = "pending"

    def lookups(self, request, model_admin):
        return [("yes", "Pending approval"), ("no", "Approved")]

    def queryset(self, request, queryset):
        if self.value() == "yes":
            return queryset.filter(
                status=Doctor.Status.DRAFT, owner__isnull=False
            )
        if self.value() == "no":
            return queryset.filter(status=Doctor.Status.PUBLISHED)
        return queryset


@admin.register(Doctor)
class DoctorAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "city",
        "status",
        "featured",
        "years_experience",
        "owner",
        "created_at",
    )
    list_filter = (PendingApprovalFilter, "status", "gender", "featured", "city")
    search_fields = ("name", "qualifications", "phone", "email", "slug")
    prepopulated_fields = {"slug": ("name",)}
    filter_horizontal = ("specialties",)
    list_editable = ("status", "featured")
    readonly_fields = (
        "created_at",
        "updated_at",
        "claim_token",
        "claim_token_expires_at",
    )
    inlines = [ClinicInline, DoctorPhotoInline]
    actions = [generate_claim_link, "publish_selected"]

    @admin.action(description="Publish selected (approve)")
    def publish_selected(self, request, queryset):
        updated = queryset.update(status=Doctor.Status.PUBLISHED)
        self.message_user(request, f"{updated} doctor(s) published.")


@admin.register(Clinic)
class ClinicAdmin(admin.ModelAdmin):
    list_display = ("name", "doctor", "area", "phone")
    search_fields = ("name", "area", "doctor__name")
    autocomplete_fields = ("doctor",)


@admin.register(DoctorPhoto)
class DoctorPhotoAdmin(admin.ModelAdmin):
    list_display = ("doctor", "is_primary", "uploaded_at")
    list_filter = ("is_primary",)
    search_fields = ("doctor__name",)
    readonly_fields = ("uploaded_at",)
