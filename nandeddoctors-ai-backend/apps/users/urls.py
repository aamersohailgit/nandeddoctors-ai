"""URL routing for the users app — DPDP + OTP auth."""

from django.urls import path

from .views import MeDeleteView, MeExportView, MeView
from .views_otp import (
    add_identifier_request,
    add_identifier_verify,
    logout_view,
    otp_request,
    otp_verify,
    signup_details,
)

urlpatterns = [
    path("me/", MeView.as_view(), name="me"),
    path("me/export/", MeExportView.as_view(), name="me-export"),
    path("me/delete/", MeDeleteView.as_view(), name="me-delete"),
    # OTP auth
    path("auth/otp/request", otp_request, name="otp-request"),
    path("auth/otp/verify", otp_verify, name="otp-verify"),
    path("auth/otp/signup-details", signup_details, name="otp-signup-details"),
    # Add identifier (authenticated)
    path("auth/me/logout", logout_view, name="me-logout"),
    path(
        "auth/me/identifiers/request",
        add_identifier_request,
        name="me-add-identifier-request",
    ),
    path(
        "auth/me/identifiers/verify",
        add_identifier_verify,
        name="me-add-identifier-verify",
    ),
]
