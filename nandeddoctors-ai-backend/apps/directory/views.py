"""DRF views for the directory app.

Public read endpoints:
  GET /api/v1/directory/doctors/           - list published doctors
  GET /api/v1/directory/doctors/<slug>/    - single doctor profile
  GET /api/v1/directory/doctors/search/?q= - text search (used by chat tool)

Doctor self-service (JWT required):
  POST  /api/v1/directory/doctors/claim/   - claim doctor profile via token
  GET   /api/v1/directory/me/doctor/       - my profile
  PATCH /api/v1/directory/me/doctor/       - partial update my profile
  POST  /api/v1/directory/me/doctor/photo/ - upload profile photo
  CRUD  /api/v1/directory/me/clinics/      - manage my clinics
"""

from __future__ import annotations

import logging
import math
from typing import Any

from django.contrib.auth import get_user_model
from django.db.models import Q
from django.utils import timezone
from rest_framework import filters, mixins, parsers, permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.tokens import RefreshToken

from .models import Clinic, Doctor, DoctorPhoto, Specialty
from .serializers import (
    ClinicWriteSerializer,
    DoctorDetailSerializer,
    DoctorListSerializer,
    DoctorSelfSerializer,
    SpecialtySerializer,
)

logger = logging.getLogger(__name__)
User = get_user_model()

_MAX_PHOTO_BYTES = 5 * 1024 * 1024  # 5 MB
_ALLOWED_PHOTO_CONTENT_TYPES = {"image/jpeg", "image/png", "image/webp"}
_CLAIM_GENERIC_ERROR = "Invalid or expired claim link."


def _haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance between two lat/lng pairs, in km."""
    r = 6371.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


# ---------------------------------------------------------------------------
# Public read-only viewsets
# ---------------------------------------------------------------------------


class SpecialtyViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Specialty.objects.all()
    serializer_class = SpecialtySerializer
    lookup_field = "slug"


class DoctorViewSet(viewsets.ReadOnlyModelViewSet):
    """Public doctor directory. Only `published` doctors are returned."""

    lookup_field = "slug"
    filter_backends = [filters.OrderingFilter, filters.SearchFilter]
    ordering_fields = ["created_at", "years_experience", "featured"]
    ordering = ["-featured", "-years_experience"]
    search_fields = ["name", "qualifications", "area", "specialties__name_en"]

    def get_queryset(self):
        return Doctor.objects.filter(status=Doctor.Status.PUBLISHED).prefetch_related(
            "specialties", "clinics"
        )

    def get_serializer_class(self):
        if self.action == "retrieve":
            return DoctorDetailSerializer
        return DoctorListSerializer

    # ------------------------------------------------------------------
    # /api/v1/directory/doctors/search/?q=headache&lat=19.1&lng=77.3
    # Used by the chat agent's `searchDoctors` tool.
    # ------------------------------------------------------------------
    @action(detail=False, methods=["get"], url_path="search")
    def search(self, request: Request) -> Response:
        q = (request.query_params.get("q") or "").strip()
        lat = request.query_params.get("lat")
        lng = request.query_params.get("lng")
        limit = min(int(request.query_params.get("limit", "5")), 20)

        base_qs = self.get_queryset()
        qs = base_qs

        def _token_q(token: str) -> Q:
            return (
                Q(name__icontains=token)
                | Q(qualifications__icontains=token)
                | Q(area__icontains=token)
                | Q(bio_en__icontains=token)
                | Q(bio_hi__icontains=token)
                | Q(bio_mr__icontains=token)
                | Q(specialties__name_en__icontains=token)
                | Q(specialties__name_hi__icontains=token)
                | Q(specialties__name_mr__icontains=token)
                | Q(specialties__slug__icontains=token)
            )

        if q:
            tokens = [t for t in q.split() if t]
            # Try AND across tokens first (strict match).
            strict = base_qs
            for token in tokens:
                strict = strict.filter(_token_q(token))
            strict = strict.distinct()

            if strict.exists():
                qs = strict
            elif len(tokens) > 1:
                # Fallback: OR across tokens — chat agent commonly sends
                # compound queries like "severe headache neurology" where
                # only "headache" hits the bio.
                or_q = Q()
                for token in tokens:
                    or_q |= _token_q(token)
                qs = base_qs.filter(or_q).distinct()
            else:
                qs = strict

        results: list[dict[str, Any]] = []
        for doc in qs:
            data = DoctorListSerializer(doc).data
            if lat and lng and doc.latitude is not None and doc.longitude is not None:
                try:
                    distance = _haversine_km(
                        float(lat),
                        float(lng),
                        float(doc.latitude),
                        float(doc.longitude),
                    )
                    data["distance_km"] = round(distance, 2)
                except (TypeError, ValueError):
                    data["distance_km"] = None
            else:
                data["distance_km"] = None
            results.append(data)

        if any(r.get("distance_km") is not None for r in results):
            results.sort(
                key=lambda r: (
                    r["distance_km"] is None,
                    r["distance_km"] or 1e9,
                )
            )
        else:
            results.sort(
                key=lambda r: (
                    -int(r.get("featured", False)),
                    -(r.get("years_experience") or 0),
                )
            )

        return Response(
            {"count": len(results), "results": results[:limit]},
            status=status.HTTP_200_OK,
        )


# ---------------------------------------------------------------------------
# Doctor claim endpoint
# ---------------------------------------------------------------------------


class ClaimDoctorView(APIView):
    """Validate a one-time claim token and issue a JWT pair.

    POST /api/v1/directory/doctors/claim/
    Body: { "token": "<uuid>", "phone": "<E.164>" }

    Links the doctor profile to a Django User (created on first claim).
    Returns a generic error on any failure to prevent token/record
    enumeration.
    """

    permission_classes = [permissions.AllowAny]

    def post(self, request: Request) -> Response:
        raw_token = (request.data.get("token") or "").strip()
        phone = (request.data.get("phone") or "").strip()

        if not raw_token or not phone:
            return Response(
                {"detail": _CLAIM_GENERIC_ERROR},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            doctor = Doctor.objects.select_related("owner").get(claim_token=raw_token)
        except Doctor.DoesNotExist:
            logger.info("claim.token_not_found")
            return Response(
                {"detail": _CLAIM_GENERIC_ERROR},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Token expiry check
        if doctor.claim_token_expires_at is None or timezone.now() > doctor.claim_token_expires_at:
            logger.info("claim.token_expired")
            return Response(
                {"detail": _CLAIM_GENERIC_ERROR},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Phone must match the doctor's record
        if doctor.phone != phone:
            logger.info("claim.phone_mismatch")
            return Response(
                {"detail": _CLAIM_GENERIC_ERROR},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Already claimed (owner set, token consumed)
        if doctor.owner is not None:
            logger.info("claim.already_claimed")
            return Response(
                {"detail": _CLAIM_GENERIC_ERROR},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Create or fetch User keyed on phone
        user, created = User.objects.get_or_create(
            username=phone,
            defaults={"is_active": True},
        )

        # Link and consume token
        doctor.owner = user
        doctor.claim_token = None
        doctor.claim_token_expires_at = None
        doctor.save(
            update_fields=[
                "owner",
                "claim_token",
                "claim_token_expires_at",
                "updated_at",
            ]
        )

        logger.info(
            "claim.success",
            extra={"doctor_id": str(doctor.id), "created_user": created},
        )

        refresh = RefreshToken.for_user(user)
        return Response(
            {"access": str(refresh.access_token), "refresh": str(refresh)},
            status=status.HTTP_200_OK,
        )


# ---------------------------------------------------------------------------
# Doctor self-service: profile + photo
# ---------------------------------------------------------------------------


def _get_doctor_for_user(user) -> Doctor | None:
    try:
        return user.doctor_profile
    except Doctor.DoesNotExist:
        return None


_NO_PROFILE = {"detail": "No doctor profile linked to this account."}


class DoctorMeView(APIView):
    """Read or partially update the authenticated doctor's own profile.

    GET /api/v1/directory/me/doctor/ - full profile.
    PATCH /api/v1/directory/me/doctor/ - partial update; accepts
    specialty_slugs list to replace the M2M set.
    """

    permission_classes = [permissions.IsAuthenticated]

    def get(self, request: Request) -> Response:
        doctor = _get_doctor_for_user(request.user)
        if doctor is None:
            return Response(_NO_PROFILE, status=status.HTTP_404_NOT_FOUND)
        doctor = Doctor.objects.prefetch_related("specialties", "clinics", "photos").get(
            pk=doctor.pk
        )
        return Response(DoctorSelfSerializer(doctor).data)

    def patch(self, request: Request) -> Response:
        doctor = _get_doctor_for_user(request.user)
        if doctor is None:
            return Response(_NO_PROFILE, status=status.HTTP_404_NOT_FOUND)
        serializer = DoctorSelfSerializer(doctor, data=request.data, partial=True)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        serializer.save()
        logger.info("doctor.self_updated", extra={"doctor_id": str(doctor.id)})
        return Response(serializer.data)


class DoctorPhotoUploadView(APIView):
    """Upload a primary profile photo for the authenticated doctor.

    POST /api/v1/directory/me/doctor/photo/
    Accepts JPEG, PNG, or WebP; max 5 MB. Creates a DoctorPhoto row
    and demotes any previous primary photo.
    """

    permission_classes = [permissions.IsAuthenticated]
    parser_classes = [parsers.MultiPartParser]

    def post(self, request: Request) -> Response:
        doctor = _get_doctor_for_user(request.user)
        if doctor is None:
            return Response(_NO_PROFILE, status=status.HTTP_404_NOT_FOUND)

        image_file = request.FILES.get("image")
        if image_file is None:
            return Response(
                {"detail": "No image file provided. Use field name 'image'."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        content_type = getattr(image_file, "content_type", "")
        if content_type not in _ALLOWED_PHOTO_CONTENT_TYPES:
            return Response(
                {"detail": (f"Unsupported file type '{content_type}'. Allowed: jpeg, png, webp.")},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if image_file.size > _MAX_PHOTO_BYTES:
            return Response(
                {"detail": "Image too large. Maximum size is 5 MB."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        DoctorPhoto.objects.filter(doctor=doctor, is_primary=True).update(is_primary=False)

        photo = DoctorPhoto.objects.create(
            doctor=doctor,
            image=image_file,
            is_primary=True,
        )
        logger.info(
            "doctor.photo_uploaded",
            extra={
                "doctor_id": str(doctor.id),
                "photo_id": str(photo.id),
            },
        )
        return Response(
            {"id": str(photo.id), "is_primary": photo.is_primary},
            status=status.HTTP_201_CREATED,
        )


# ---------------------------------------------------------------------------
# Clinic self-service (ModelViewSet scoped to authed doctor)
# ---------------------------------------------------------------------------


class ClinicMeViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    mixins.UpdateModelMixin,
    mixins.DestroyModelMixin,
    viewsets.GenericViewSet,
):
    """CRUD /api/v1/directory/me/clinics/ scoped to the requesting doctor."""

    permission_classes = [permissions.IsAuthenticated]
    serializer_class = ClinicWriteSerializer

    def get_queryset(self):
        doctor = _get_doctor_for_user(self.request.user)
        if doctor is None:
            return Clinic.objects.none()
        return Clinic.objects.filter(doctor=doctor)

    def perform_create(self, serializer: ClinicWriteSerializer) -> None:
        doctor = _get_doctor_for_user(self.request.user)
        if doctor is None:
            raise PermissionDenied("No doctor profile linked to this account.")
        serializer.save(doctor=doctor)
