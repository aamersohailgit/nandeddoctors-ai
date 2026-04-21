"""Input/output serializers for the OTP endpoints."""

from rest_framework import serializers

from apps.users.otp_utils import detect_channel, normalise_identifier


class IdentifierInputSerializer(serializers.Serializer):
    identifier = serializers.CharField(max_length=255)

    def validate_identifier(self, raw: str) -> str:
        try:
            return normalise_identifier(raw)
        except ValueError as e:
            raise serializers.ValidationError(str(e)) from e

    @property
    def channel(self) -> str:
        return detect_channel(self.validated_data["identifier"])


class VerifyInputSerializer(IdentifierInputSerializer):
    code = serializers.RegexField(regex=r"^\d{6}$")


class SignupDetailsSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=200)
    city = serializers.CharField(max_length=80, required=False, default="Nanded")
    specialty_slug = serializers.SlugField(max_length=80)
    registration_number = serializers.RegexField(regex=r"^[A-Z]{2,3}/?\d{2,6}$")
    primary_clinic_name = serializers.CharField(max_length=200)


class TokenPairSerializer(serializers.Serializer):
    access = serializers.CharField()
    refresh = serializers.CharField()
    doctor_id = serializers.UUIDField()
    is_new_signup = serializers.BooleanField()
