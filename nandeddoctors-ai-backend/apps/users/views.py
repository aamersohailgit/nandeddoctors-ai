"""DPDP data-subject views — me, export, delete (F-S-010)."""

import logging

from django.utils import timezone
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import PatientProfile
from .serializers import PatientProfileExportSerializer, PatientProfileSerializer

logger = logging.getLogger(__name__)


def _get_own_profile(request: Request) -> PatientProfile:
    """Return the PatientProfile for the authenticated user.

    Raises PatientProfile.DoesNotExist if the user has no profile yet.
    The object-ownership check is implicit: we always filter on request.user,
    so one authenticated user can never retrieve another's profile here.
    """
    return PatientProfile.objects.get(user=request.user)


class MeView(APIView):
    """GET /api/v1/me/ — return the current user's own profile."""

    permission_classes = [IsAuthenticated]

    def get(self, request: Request) -> Response:
        try:
            profile = _get_own_profile(request)
        except PatientProfile.DoesNotExist:
            return Response(
                {"detail": "Profile not found."},
                status=status.HTTP_404_NOT_FOUND,
            )
        serializer = PatientProfileSerializer(profile)
        return Response(serializer.data)


class MeExportView(APIView):
    """GET /api/v1/me/export/ — DPDP data export bundle.

    Returns a JSON document containing the user's full profile plus all
    linked data (chat sessions, messages).  The Content-Disposition header
    marks the response as a downloadable file so browsers offer a Save dialog.

    Only the authenticated user's own data is ever returned — see
    _get_own_profile() which hard-filters on request.user.
    """

    permission_classes = [IsAuthenticated]

    def get(self, request: Request) -> Response:
        try:
            profile = _get_own_profile(request)
        except PatientProfile.DoesNotExist:
            return Response(
                {"detail": "Profile not found."},
                status=status.HTTP_404_NOT_FOUND,
            )
        serializer = PatientProfileExportSerializer(profile)
        response = Response(serializer.data)
        response["Content-Disposition"] = (
            f'attachment; filename="my-data-{profile.id}.json"'
        )
        return response


class MeDeleteView(APIView):
    """DELETE /api/v1/me/delete/ — DPDP right-to-erasure (soft delete).

    Sets deleted_at = now(), anonymises full_name to "Deleted User", and
    clears phone_e164 (set to NULL).  The PatientProfile row is kept so that
    foreign-key references in audit logs remain intact, but all PII is
    overwritten.

    Returns 204 No Content on success.

    Only the authenticated user's own profile is ever erased — the view
    fetches via _get_own_profile(request) which filters on request.user.
    """

    permission_classes = [IsAuthenticated]

    def delete(self, request: Request) -> Response:
        try:
            profile = _get_own_profile(request)
        except PatientProfile.DoesNotExist:
            return Response(
                {"detail": "Profile not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        if profile.deleted_at is not None:
            # Idempotent: already deleted — return 204 without re-processing.
            return Response(status=status.HTTP_204_NO_CONTENT)

        # Anonymise PII in-place (DPDP erasure).
        profile.deleted_at = timezone.now()
        profile.full_name = "Deleted User"
        profile.phone_e164 = None
        profile.save(update_fields=["deleted_at", "full_name", "phone_e164"])

        # Structured log — no PII in message or extra fields.
        logger.info(
            "users.profile.deleted",
            extra={"profile_id": str(profile.id)},
        )

        return Response(status=status.HTTP_204_NO_CONTENT)
