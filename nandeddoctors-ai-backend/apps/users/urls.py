"""URL routing for the users app — DPDP data-subject endpoints."""

from django.urls import path

from .views import MeDeleteView, MeExportView, MeView

urlpatterns = [
    path("me/", MeView.as_view(), name="me"),
    path("me/export/", MeExportView.as_view(), name="me-export"),
    path("me/delete/", MeDeleteView.as_view(), name="me-delete"),
]
