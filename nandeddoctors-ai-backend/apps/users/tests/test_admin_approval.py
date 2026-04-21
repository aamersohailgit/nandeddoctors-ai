"""Admin approval queue — filter + bulk action."""

import pytest
from django.contrib.admin.sites import AdminSite
from django.contrib.auth import get_user_model
from django.contrib.messages.storage.fallback import FallbackStorage
from django.test import RequestFactory

from apps.directory.admin import DoctorAdmin, PendingApprovalFilter
from apps.directory.models import Doctor

User = get_user_model()
pytestmark = [pytest.mark.integration, pytest.mark.django_db]


def _staff_request():
    rf = RequestFactory()
    req = rf.get("/admin/directory/doctor/")
    req.user = User.objects.create_user("s", is_staff=True, is_superuser=True)
    # RequestFactory does not wire middleware; attach storage manually.
    req.session = {}
    req._messages = FallbackStorage(req)
    return req


def test_pending_filter_shows_only_draft_with_owner():
    u = User.objects.create_user("d1")
    Doctor.objects.create(
        slug="a", name="A", owner=u, status=Doctor.Status.DRAFT
    )
    Doctor.objects.create(slug="b", name="B", status=Doctor.Status.DRAFT)
    u2 = User.objects.create_user("d2")
    Doctor.objects.create(
        slug="c", name="C", owner=u2, status=Doctor.Status.PUBLISHED
    )

    admin_inst = DoctorAdmin(Doctor, AdminSite())
    req = _staff_request()
    f = PendingApprovalFilter(
        req, {"pending": ["yes"]}, Doctor, admin_inst,
    )
    qs = f.queryset(req, Doctor.objects.all())
    names = sorted(qs.values_list("name", flat=True))
    assert names == ["A"]


def test_bulk_publish_action():
    u1 = User.objects.create_user("x1")
    u2 = User.objects.create_user("x2")
    d1 = Doctor.objects.create(
        slug="x1", name="X1", owner=u1, status=Doctor.Status.DRAFT
    )
    d2 = Doctor.objects.create(
        slug="x2", name="X2", owner=u2, status=Doctor.Status.DRAFT
    )

    admin_inst = DoctorAdmin(Doctor, AdminSite())
    req = _staff_request()
    admin_inst.publish_selected(
        req, Doctor.objects.filter(pk__in=[d1.pk, d2.pk])
    )

    d1.refresh_from_db()
    d2.refresh_from_db()
    assert d1.status == Doctor.Status.PUBLISHED
    assert d2.status == Doctor.Status.PUBLISHED
