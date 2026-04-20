"""URL routes for the directory app.

Mounted at /api/v1/directory/ from config/urls.py.

Public endpoints:
    /api/v1/directory/specialties/
    /api/v1/directory/specialties/<slug>/
    /api/v1/directory/doctors/
    /api/v1/directory/doctors/<slug>/
    /api/v1/directory/doctors/search/?q=...

Doctor self-service (JWT required):
    POST  /api/v1/directory/doctors/claim/
    GET   /api/v1/directory/me/doctor/
    PATCH /api/v1/directory/me/doctor/
    POST  /api/v1/directory/me/doctor/photo/
    CRUD  /api/v1/directory/me/clinics/

IMPORTANT: explicit paths that share a prefix with router patterns (e.g.
doctors/claim/ vs doctors/<slug>/) must be listed BEFORE router.urls so
Django's URL resolver matches them first.
"""

from django.urls import path
from rest_framework.routers import DefaultRouter

from .views import (
    ClaimDoctorView,
    ClinicMeViewSet,
    DoctorMeView,
    DoctorPhotoUploadView,
    DoctorViewSet,
    SpecialtyViewSet,
)

router = DefaultRouter()
router.register("specialties", SpecialtyViewSet, basename="specialty")
router.register("doctors", DoctorViewSet, basename="doctor")
router.register("me/clinics", ClinicMeViewSet, basename="me-clinic")

# Explicit paths FIRST so they take priority over router slug patterns.
urlpatterns = [
    path(
        "doctors/claim/",
        ClaimDoctorView.as_view(),
        name="doctor-claim",
    ),
    path(
        "me/doctor/photo/",
        DoctorPhotoUploadView.as_view(),
        name="me-doctor-photo",
    ),
    path(
        "me/doctor/",
        DoctorMeView.as_view(),
        name="me-doctor",
    ),
] + router.urls
