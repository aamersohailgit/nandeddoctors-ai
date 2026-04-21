"""OTP auth views — request, verify, signup-details, add-identifier."""

import logging

from django_ratelimit.decorators import ratelimit
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from apps.users.models import OtpCode
from apps.users.otp_delivery import DeliveryError, send_otp
from apps.users.serializers_otp import IdentifierInputSerializer

logger = logging.getLogger(__name__)


def _no_store(response: Response) -> Response:
    response["Cache-Control"] = "no-store"
    return response


@api_view(["POST"])
@permission_classes([AllowAny])
@ratelimit(key="ip", rate="20/h", block=False)
def otp_request(request):
    """POST /api/v1/auth/otp/request — always returns 202 (enum-proof)."""
    ser = IdentifierInputSerializer(data=request.data)
    if not ser.is_valid():
        return _no_store(Response(status=status.HTTP_202_ACCEPTED))

    identifier = ser.validated_data["identifier"]
    channel = ser.channel

    from django_ratelimit.core import is_ratelimited

    if is_ratelimited(
        request,
        group="otp:identifier",
        key=lambda _g, _r: identifier,
        rate="3/h",
        increment=True,
    ):
        return _no_store(Response(status=status.HTTP_202_ACCEPTED))

    code = OtpCode.create_for(identifier, channel=channel)
    try:
        send_otp(identifier, channel=channel, code=code.raw_code)
    except DeliveryError:
        logger.warning("OTP delivery failed for channel=%s", channel)
    return _no_store(Response(status=status.HTTP_202_ACCEPTED))


from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils import timezone
from rest_framework_simplejwt.tokens import RefreshToken

from apps.directory.models import Doctor
from apps.users.models import AuthIdentifier, OtpCode
from apps.users.serializers_otp import VerifyInputSerializer

User = get_user_model()


def _issue_tokens(user) -> dict[str, str]:
    refresh = RefreshToken.for_user(user)
    return {"access": str(refresh.access_token), "refresh": str(refresh)}


def _get_or_create_doctor_user(identifier: str, channel: str):
    """Return (user, doctor, is_new_signup). Creates both if missing."""
    user = AuthIdentifier.resolve_user(channel=channel, value=identifier)
    if user is not None:
        doctor = Doctor.objects.get(owner=user)
        return user, doctor, False

    with transaction.atomic():
        username_base = identifier.replace("@", "_at_").replace("+", "")[:140]
        username = username_base
        i = 0
        while User.objects.filter(username=username).exists():
            i += 1
            username = f"{username_base}_{i}"
        user = User.objects.create_user(
            username=username,
            email=identifier if channel == "email" else "",
        )
        AuthIdentifier.objects.create(
            user=user, channel=channel, value=identifier,
            verified_at=timezone.now(),
        )
        slug_base = username[:100].lower()
        slug = slug_base
        j = 0
        while Doctor.objects.filter(slug=slug).exists():
            j += 1
            slug = f"{slug_base}-{j}"
        doctor = Doctor.objects.create(
            slug=slug,
            name="(pending)",
            owner=user,
            status=Doctor.Status.DRAFT,
            phone=identifier if channel == "whatsapp" else "",
            email=identifier if channel == "email" else "",
        )
    return user, doctor, True


@api_view(["POST"])
@permission_classes([AllowAny])
def otp_verify(request):
    """POST /api/v1/auth/otp/verify — returns JWT pair + doctor_id."""
    ser = VerifyInputSerializer(data=request.data)
    ser.is_valid(raise_exception=True)
    identifier = ser.validated_data["identifier"]
    channel = ser.channel
    candidate = ser.validated_data["code"]

    code = (
        OtpCode.objects
        .filter(identifier=identifier, channel=channel, consumed_at__isnull=True)
        .order_by("-created_at")
        .first()
    )
    if code is None:
        return _no_store(
            Response({"detail": "expired"}, status=status.HTTP_400_BAD_REQUEST)
        )
    if code.expires_at <= timezone.now():
        return _no_store(
            Response({"detail": "expired"}, status=status.HTTP_400_BAD_REQUEST)
        )
    if not code.verify(candidate):
        return _no_store(
            Response({"detail": "invalid_code"}, status=status.HTTP_400_BAD_REQUEST)
        )

    user, doctor, is_new = _get_or_create_doctor_user(identifier, channel)
    tokens = _issue_tokens(user)
    return _no_store(
        Response(
            {
                **tokens,
                "doctor_id": str(doctor.id),
                "is_new_signup": is_new,
            },
            status=status.HTTP_200_OK,
        )
    )


from rest_framework.permissions import IsAuthenticated
from rest_framework_simplejwt.exceptions import TokenError

from apps.directory.models import Clinic, Specialty
from apps.users.serializers_otp import SignupDetailsSerializer


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def signup_details(request):
    ser = SignupDetailsSerializer(data=request.data)
    ser.is_valid(raise_exception=True)
    data = ser.validated_data

    try:
        doctor = Doctor.objects.get(owner=request.user)
    except Doctor.DoesNotExist:
        return Response(
            {"detail": "no_draft_doctor"}, status=status.HTTP_400_BAD_REQUEST
        )

    try:
        spec = Specialty.objects.get(slug=data["specialty_slug"])
    except Specialty.DoesNotExist:
        return Response(
            {"detail": "unknown_specialty"}, status=status.HTTP_400_BAD_REQUEST
        )

    with transaction.atomic():
        doctor.name = data["name"]
        doctor.city = data.get("city", "Nanded")
        doctor.registration_number = data["registration_number"]
        doctor.save(update_fields=["name", "city", "registration_number"])
        doctor.specialties.add(spec)

        clinic_name = data["primary_clinic_name"]
        Clinic.objects.get_or_create(
            doctor=doctor,
            name=clinic_name,
            defaults={"sort_order": 0},
        )

    return _no_store(
        Response(
            {
                "doctor_id": str(doctor.id),
                "status": doctor.status,
                "name": doctor.name,
            },
            status=status.HTTP_200_OK,
        )
    )


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def logout_view(request):
    refresh = request.data.get("refresh")
    if not refresh:
        return Response({"detail": "refresh_required"}, status=400)
    try:
        RefreshToken(refresh).blacklist()
    except TokenError:
        pass
    return Response(status=status.HTTP_205_RESET_CONTENT)


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def add_identifier_request(request):
    ser = IdentifierInputSerializer(data=request.data)
    if not ser.is_valid():
        return _no_store(Response(status=status.HTTP_202_ACCEPTED))
    identifier = ser.validated_data["identifier"]
    channel = ser.channel
    code = OtpCode.create_for(identifier, channel=channel)
    try:
        send_otp(identifier, channel=channel, code=code.raw_code)
    except DeliveryError:
        pass
    return _no_store(Response(status=status.HTTP_202_ACCEPTED))


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def add_identifier_verify(request):
    ser = VerifyInputSerializer(data=request.data)
    ser.is_valid(raise_exception=True)
    identifier = ser.validated_data["identifier"]
    channel = ser.channel
    candidate = ser.validated_data["code"]

    owner = AuthIdentifier.resolve_user(channel=channel, value=identifier)
    if owner is not None and owner != request.user:
        return _no_store(
            Response({"detail": "identifier_in_use"}, status=status.HTTP_409_CONFLICT)
        )

    code = (
        OtpCode.objects.filter(
            identifier=identifier, channel=channel, consumed_at__isnull=True
        )
        .order_by("-created_at")
        .first()
    )
    if code is None or code.expires_at <= timezone.now():
        return _no_store(
            Response({"detail": "expired"}, status=status.HTTP_400_BAD_REQUEST)
        )
    if not code.verify(candidate):
        return _no_store(
            Response({"detail": "invalid_code"}, status=status.HTTP_400_BAD_REQUEST)
        )

    AuthIdentifier.objects.get_or_create(
        user=request.user,
        channel=channel,
        value=identifier,
        defaults={"verified_at": timezone.now()},
    )
    return _no_store(
        Response({"detail": "attached"}, status=status.HTTP_200_OK)
    )
