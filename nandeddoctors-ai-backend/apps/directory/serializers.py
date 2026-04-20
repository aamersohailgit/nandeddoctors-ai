"""DRF serializers for the directory app.

SpecialtySerializer and ClinicSerializer are nested under DoctorSerializer so
the chat agent can ground recommendations with full context in one fetch.
"""

from rest_framework import serializers

from .models import Clinic, Doctor, Specialty


class SpecialtySerializer(serializers.ModelSerializer):
    class Meta:
        model = Specialty
        fields = ["id", "slug", "name_en", "name_hi", "name_mr", "icon", "sort_order"]


class ClinicSerializer(serializers.ModelSerializer):
    class Meta:
        model = Clinic
        fields = [
            "id",
            "name",
            "address",
            "area",
            "pincode",
            "phone",
            "latitude",
            "longitude",
            "hours",
            "sort_order",
        ]


class DoctorListSerializer(serializers.ModelSerializer):
    """Compact shape for the chat tool + the public listing page."""

    specialties = SpecialtySerializer(many=True, read_only=True)
    primary_clinic = serializers.SerializerMethodField()

    class Meta:
        model = Doctor
        fields = [
            "id",
            "slug",
            "name",
            "gender",
            "photo_url",
            "qualifications",
            "years_experience",
            "languages",
            "fee_min",
            "fee_max",
            "phone",
            "whatsapp",
            "area",
            "city",
            "latitude",
            "longitude",
            "status",
            "featured",
            "specialties",
            "primary_clinic",
        ]

    def get_primary_clinic(self, obj: Doctor) -> dict | None:
        clinic = obj.clinics.order_by("sort_order", "id").first()
        if not clinic:
            return None
        return ClinicSerializer(clinic).data


class DoctorDetailSerializer(DoctorListSerializer):
    """Full shape for the doctor profile page (includes bios + all clinics)."""

    clinics = ClinicSerializer(many=True, read_only=True)

    class Meta(DoctorListSerializer.Meta):
        fields = DoctorListSerializer.Meta.fields + [
            "bio_en",
            "bio_hi",
            "bio_mr",
            "registration_number",
            "address_line1",
            "pincode",
            "email",
            "website",
            "created_at",
            "updated_at",
            "clinics",
        ]


# ---------------------------------------------------------------------------
# Self-service serializers (doctor-owned endpoints)
# ---------------------------------------------------------------------------


class DoctorSelfSerializer(serializers.ModelSerializer):
    """Fields a doctor may edit via PATCH /api/v1/directory/me/doctor/.

    specialty_slugs is write-only; on save it replaces the M2M set.
    """

    specialty_slugs = serializers.ListField(
        child=serializers.SlugField(),
        write_only=True,
        required=False,
    )

    class Meta:
        model = Doctor
        fields = [
            "id",
            "slug",
            "name",
            "gender",
            "photo_url",
            "qualifications",
            "years_experience",
            "languages",
            "bio_en",
            "bio_hi",
            "bio_mr",
            "fee_min",
            "fee_max",
            "phone",
            "whatsapp",
            "email",
            "website",
            "address_line1",
            "area",
            "city",
            "pincode",
            "latitude",
            "longitude",
            "status",
            "featured",
            "specialties",
            "specialty_slugs",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "slug", "status", "featured", "created_at", "updated_at"]
        extra_kwargs = {
            "specialties": {"read_only": True},
        }

    def validate_specialty_slugs(self, value: list[str]) -> list[str]:
        if not value:
            return value
        existing = set(Specialty.objects.filter(slug__in=value).values_list("slug", flat=True))
        missing = [s for s in value if s not in existing]
        if missing:
            raise serializers.ValidationError({"missing_slugs": missing})
        return value

    def update(self, instance: Doctor, validated_data: dict) -> Doctor:
        specialty_slugs = validated_data.pop("specialty_slugs", None)
        instance = super().update(instance, validated_data)
        if specialty_slugs is not None:
            specialties = Specialty.objects.filter(slug__in=specialty_slugs)
            instance.specialties.set(specialties)
        return instance


class ClinicWriteSerializer(serializers.ModelSerializer):
    """Clinic create/update by a doctor for their own profile."""

    class Meta:
        model = Clinic
        fields = [
            "id",
            "name",
            "address",
            "area",
            "pincode",
            "phone",
            "latitude",
            "longitude",
            "hours",
            "sort_order",
        ]
        read_only_fields = ["id"]
