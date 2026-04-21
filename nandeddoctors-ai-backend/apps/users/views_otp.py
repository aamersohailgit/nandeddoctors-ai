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
