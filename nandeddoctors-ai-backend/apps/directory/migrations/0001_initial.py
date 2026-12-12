"""Initial migration for the directory app.

Hand-written (not produced via `makemigrations`) so the MVP bootstrap can skip
straight to `migrate`. When you modify the models, regenerate normally:

    docker exec nda-backend python manage.py makemigrations directory

The shape matches `apps/directory/models.py` as of 2026-04-19.
"""

import uuid

import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True

    dependencies = []

    operations = [
        migrations.CreateModel(
            name="Specialty",
            fields=[
                (
                    "id",
                    models.UUIDField(
                        default=uuid.uuid4,
                        editable=False,
                        primary_key=True,
                        serialize=False,
                    ),
                ),
                ("slug", models.SlugField(max_length=80, unique=True)),
                ("name_en", models.CharField(max_length=120)),
                ("name_hi", models.CharField(blank=True, default="", max_length=120)),
                ("name_mr", models.CharField(blank=True, default="", max_length=120)),
                ("icon", models.CharField(blank=True, default="", max_length=50)),
                ("sort_order", models.PositiveIntegerField(default=0)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
            ],
            options={
                "verbose_name_plural": "Specialties",
                "ordering": ["sort_order", "name_en"],
            },
        ),
        migrations.CreateModel(
            name="Doctor",
            fields=[
                (
                    "id",
                    models.UUIDField(
                        default=uuid.uuid4,
                        editable=False,
                        primary_key=True,
                        serialize=False,
                    ),
                ),
                ("slug", models.SlugField(max_length=120, unique=True)),
                ("name", models.CharField(max_length=200)),
                (
                    "gender",
                    models.CharField(
                        blank=True,
                        choices=[
                            ("male", "Male"),
                            ("female", "Female"),
                            ("other", "Other"),
                        ],
                        default="",
                        max_length=10,
                    ),
                ),
                ("photo_url", models.URLField(blank=True, default="")),
                ("qualifications", models.CharField(blank=True, default="", max_length=300)),
                (
                    "registration_number",
                    models.CharField(blank=True, default="", max_length=80),
                ),
                ("years_experience", models.PositiveIntegerField(blank=True, null=True)),
                ("languages", models.JSONField(blank=True, default=list)),
                ("bio_en", models.TextField(blank=True, default="")),
                ("bio_hi", models.TextField(blank=True, default="")),
                ("bio_mr", models.TextField(blank=True, default="")),
                ("fee_min", models.PositiveIntegerField(blank=True, null=True)),
                ("fee_max", models.PositiveIntegerField(blank=True, null=True)),
                ("phone", models.CharField(blank=True, default="", max_length=20)),
                ("whatsapp", models.CharField(blank=True, default="", max_length=20)),
                ("email", models.EmailField(blank=True, default="", max_length=254)),
                ("website", models.URLField(blank=True, default="")),
                ("address_line1", models.CharField(blank=True, default="", max_length=200)),
                ("area", models.CharField(blank=True, default="", max_length=80)),
                ("city", models.CharField(default="Nanded", max_length=80)),
                ("pincode", models.CharField(blank=True, default="", max_length=10)),
                (
                    "latitude",
                    models.DecimalField(blank=True, decimal_places=6, max_digits=9, null=True),
                ),
                (
                    "longitude",
                    models.DecimalField(blank=True, decimal_places=6, max_digits=9, null=True),
                ),
                (
                    "status",
                    models.CharField(
                        choices=[
                            ("draft", "Draft"),
                            ("published", "Published"),
                            ("archived", "Archived"),
                        ],
                        default="draft",
                        max_length=12,
                    ),
                ),
                ("featured", models.BooleanField(default=False)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                (
                    "specialties",
                    models.ManyToManyField(
                        blank=True,
                        related_name="doctors",
                        to="directory.specialty",
                    ),
                ),
            ],
            options={
                "ordering": ["-created_at"],
                "indexes": [
                    models.Index(fields=["status"], name="directory_d_status_b8cfa6_idx"),
                    models.Index(fields=["city"], name="directory_d_city_6ca180_idx"),
                ],
            },
        ),
        migrations.CreateModel(
            name="Clinic",
            fields=[
                (
                    "id",
                    models.UUIDField(
                        default=uuid.uuid4,
                        editable=False,
                        primary_key=True,
                        serialize=False,
                    ),
                ),
                ("name", models.CharField(max_length=200)),
                ("address", models.CharField(blank=True, default="", max_length=300)),
                ("area", models.CharField(blank=True, default="", max_length=80)),
                ("pincode", models.CharField(blank=True, default="", max_length=10)),
                ("phone", models.CharField(blank=True, default="", max_length=20)),
                (
                    "latitude",
                    models.DecimalField(blank=True, decimal_places=6, max_digits=9, null=True),
                ),
                (
                    "longitude",
                    models.DecimalField(blank=True, decimal_places=6, max_digits=9, null=True),
                ),
                ("hours", models.JSONField(blank=True, null=True)),
                ("sort_order", models.PositiveIntegerField(default=0)),
                (
                    "doctor",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="clinics",
                        to="directory.doctor",
                    ),
                ),
            ],
            options={
                "ordering": ["sort_order"],
            },
        ),
    ]
