"""URL routing for the users app — DPDP + OTP auth."""

from django.urls import path

from .views import MeDeleteView, MeExportView, MeView
from .views_otp import otp_request, otp_verify, signup_details

urlpatterns = [
    path("me/", MeView.as_view(), name="me"),
    path("me/export/", MeExportView.as_view(), name="me-export"),
    path("me/delete/", MeDeleteView.as_view(), name="me-delete"),
    # OTP auth
    path("auth/otp/request", otp_request, name="otp-request"),
    path("auth/otp/verify", otp_verify, name="otp-verify"),
    path("auth/otp/signup-details", signup_details, name="otp-signup-details"),
]
