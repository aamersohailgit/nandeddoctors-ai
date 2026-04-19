"""URL configuration for the Nanded Doctors AI backend."""

from django.contrib import admin
from django.urls import include, path
from django_otp.admin import OTPAdminSite
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

# Require TOTP MFA for all Django admin access (F-S-004).
# Any staff user who logs in without a verified OTP device will be redirected
# to the OTP challenge screen before gaining access to admin views.
admin.site.__class__ = OTPAdminSite

urlpatterns = [
    path("admin/", admin.site.urls),
    path(
        "api/v1/",
        include(
            [
                path("directory/", include("apps.directory.urls")),
                path("engagement/", include("apps.engagement.urls")),
                path("chat/", include("apps.chat.urls")),
                path("", include("apps.users.urls")),
            ]
        ),
    ),
    # JWT auth endpoints
    path("api/v1/auth/token/", TokenObtainPairView.as_view(), name="token_obtain_pair"),
    path("api/v1/auth/token/refresh/", TokenRefreshView.as_view(), name="token_refresh"),
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="docs"),
]
