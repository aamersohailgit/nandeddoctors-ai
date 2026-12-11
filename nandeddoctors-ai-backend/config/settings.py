"""Django settings for the Nanded Doctors AI backend."""

import os
from pathlib import Path

import dj_database_url
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent

# Multi-env loading: DJANGO_ENV picks which file to load.
#   dev  → .env.dev   (local Supabase CLI; committed — keys are deterministic)
#   uat  → .env.uat   (remote Supabase Cloud UAT project; gitignored)
#   prod → .env.prod  (remote Supabase Cloud prod; gitignored)
#
# On Vercel / CI, envs come from the platform — no file needed. The loader is
# a no-op when the file doesn't exist.
DJANGO_ENV = os.environ.get("DJANGO_ENV", "dev")
_env_file = BASE_DIR / f".env.{DJANGO_ENV}"
if _env_file.exists():
    load_dotenv(_env_file)
else:
    # Fallback: unscoped .env (for quick one-off overrides)
    load_dotenv(BASE_DIR / ".env")

# Sentry (F-S-008) — initialise before INSTALLED_APPS so the SDK is active
# for the full Django startup sequence.  No-op when SENTRY_DSN is unset.
from config.sentry import init_sentry  # noqa: E402

init_sentry()


# Quick-start development settings - unsuitable for production
# See https://docs.djangoproject.com/en/5.2/howto/deployment/checklist/

SECRET_KEY = os.environ.get(
    "SECRET_KEY",
    "django-insecure-dev-only-change-me",
)

DEBUG = os.environ.get("DJANGO_DEBUG", "True").lower() == "true"

ALLOWED_HOSTS = os.environ.get(
    "DJANGO_ALLOWED_HOSTS",
    "localhost,127.0.0.1,.vercel.app",
).split(",")


# Application definition

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    # Third-party
    "rest_framework",
    "drf_spectacular",
    "corsheaders",
    # django-otp — admin TOTP MFA (F-S-004)
    "django_otp",
    "django_otp.plugins.otp_totp",
    # Our apps
    "apps.directory",
    "apps.engagement",
    "apps.chat",
    "apps.users",
    "apps.leads",
    "rest_framework_simplejwt.token_blacklist",
]

MIDDLEWARE = [
    "corsheaders.middleware.CorsMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    # OTPMiddleware must come directly after AuthenticationMiddleware (F-S-004)
    "django_otp.middleware.OTPMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"


# Database
# https://docs.djangoproject.com/en/5.2/ref/settings/#databases
# Reads DATABASE_URL from env. Defaults to local sqlite for first-run dev.

def _sanitize_db_url(raw: str) -> str:
    """URL-encode the password portion of a Postgres DSN when it contains
    characters that Python's urlparse would misread as delimiters (e.g. `@`,
    `?`, `#`, `/`). Supabase auto-generated passwords frequently include these.
    """
    if not raw or "://" not in raw:
        return raw
    scheme, rest = raw.split("://", 1)
    if "@" not in rest or ":" not in rest.split("@", 1)[0]:
        return raw
    userinfo, _, authority = rest.rpartition("@")
    user, _, password = userinfo.partition(":")
    from urllib.parse import quote

    return f"{scheme}://{user}:{quote(password, safe='')}@{authority}"


_raw_db_url = os.environ.get("DATABASE_URL", "")
if _raw_db_url:
    os.environ["DATABASE_URL"] = _sanitize_db_url(_raw_db_url)

DATABASES = {
    "default": dj_database_url.config(
        default="sqlite:///" + str(BASE_DIR / "db.sqlite3"),
        conn_max_age=0,  # Serverless-friendly: close connection per request
        conn_health_checks=True,
    ),
}

# django-ratelimit backing store — DB cache avoids an extra Redis dependency
# and is serverless-safe (one round-trip per request).
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.db.DatabaseCache",
        "LOCATION": "nda_ratelimit_cache",
    },
}

# OTP endpoints use django-ratelimit; in DEBUG we relax limits for manual
# testing.  Never set this to True in prod.
RATELIMIT_ENABLE = True


# Password validation
# https://docs.djangoproject.com/en/5.2/ref/settings/#auth-password-validators

AUTH_PASSWORD_VALIDATORS = [
    {
        "NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.CommonPasswordValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.NumericPasswordValidator",
    },
]


# Internationalization
# https://docs.djangoproject.com/en/5.2/topics/i18n/

LANGUAGE_CODE = "en-in"

TIME_ZONE = "Asia/Kolkata"

USE_I18N = True

USE_TZ = True


# Static files (CSS, JavaScript, Images)
# https://docs.djangoproject.com/en/5.2/howto/static-files/

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

STORAGES = {
    "default": {
        "BACKEND": "django.core.files.storage.FileSystemStorage",
    },
    "staticfiles": {
        # Non-manifest: Vercel Python build doesn't run collectstatic, so the
        # manifest would be missing and every `{% static %}` call would 500.
        "BACKEND": "whitenoise.storage.CompressedStaticFilesStorage",
    },
}

# Serve static files via WhiteNoise finders (no collectstatic required). Admin
# CSS/JS ships inside django.contrib — finders locate them at request time.
WHITENOISE_USE_FINDERS = True
WHITENOISE_AUTOREFRESH = False

# Required for Django admin POST on preview/prod Vercel URLs
CSRF_TRUSTED_ORIGINS = os.environ.get(
    "CSRF_TRUSTED_ORIGINS",
    "https://*.vercel.app",
).split(",")


# Default primary key field type
# https://docs.djangoproject.com/en/5.2/ref/settings/#default-auto-field

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"


# Django REST Framework

REST_FRAMEWORK = {
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework_simplejwt.authentication.JWTAuthentication",
        "rest_framework.authentication.SessionAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticatedOrReadOnly",
    ],
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination",
    "PAGE_SIZE": 20,
}


# drf-spectacular (OpenAPI schema)

SPECTACULAR_SETTINGS = {
    "TITLE": "Nanded Doctors API",
    "DESCRIPTION": "AI chat-first doctor directory — Django DRF backend",
    "VERSION": "0.1.0",
    "SERVE_INCLUDE_SCHEMA": False,
}


# CORS

CORS_ALLOWED_ORIGINS = os.environ.get(
    "CORS_ALLOWED_ORIGINS",
    "http://localhost:3000",
).split(",")


# ---------------------------------------------------------------------------
# WhatsApp Cloud API (engagement app)
# ---------------------------------------------------------------------------
# WHATSAPP_VERIFY_TOKEN — token you set in the Meta App Dashboard webhook config.
# WHATSAPP_APP_SECRET  — app secret from Meta App Settings > Basic.
# WHATSAPP_APP_SECRET is required: the webhook rejects every POST (403) when it
# is missing, unless DJANGO_ENV=dev AND WHATSAPP_ALLOW_UNSIGNED=1.
# ---------------------------------------------------------------------------

WHATSAPP_VERIFY_TOKEN: str = os.environ.get("WHATSAPP_VERIFY_TOKEN", "")
WHATSAPP_APP_SECRET: str = os.environ.get("WHATSAPP_APP_SECRET", "")
# Local-only escape hatch: accept unsigned webhook POSTs when DJANGO_ENV=dev AND
# this is "1". Never set it on Vercel.
WHATSAPP_ALLOW_UNSIGNED: bool = os.environ.get("WHATSAPP_ALLOW_UNSIGNED", "") == "1"
WHATSAPP_PHONE_NUMBER_ID: str = os.environ.get("WHATSAPP_PHONE_NUMBER_ID", "")
# Permanent system-user token. WHATSAPP_TOKEN is the older name the web app uses.
WHATSAPP_ACCESS_TOKEN: str = os.environ.get("WHATSAPP_ACCESS_TOKEN") or os.environ.get(
    "WHATSAPP_TOKEN", ""
)
# Graph API version for outbound calls; bump when Meta deprecates it.
WHATSAPP_GRAPH_VERSION: str = os.environ.get("WHATSAPP_GRAPH_VERSION", "v23.0")
WHATSAPP_AUTH_TEMPLATE_NAME: str = os.environ.get(
    "WHATSAPP_AUTH_TEMPLATE_NAME", "doctor_login_otp"
)

# MSG91 email provider
MSG91_AUTHKEY: str = os.environ.get("MSG91_AUTHKEY", "")
MSG91_FROM_EMAIL: str = os.environ.get(
    "MSG91_FROM_EMAIL", "noreply@nandeddoctors.com"
)
# Template must exist in the MSG91 dashboard and expose an ``otp`` variable.
MSG91_EMAIL_TEMPLATE_ID: str = os.environ.get("MSG91_EMAIL_TEMPLATE_ID", "")
# Verified sending domain; defaults to the domain of MSG91_FROM_EMAIL.
MSG91_EMAIL_DOMAIN: str = os.environ.get("MSG91_EMAIL_DOMAIN", "")


# ---------------------------------------------------------------------------
# Logging (F-S-014)
# ---------------------------------------------------------------------------
# Console handler at INFO; django.request kept at WARNING to avoid logging
# full request paths — query strings can carry patient names or phone numbers
# (DPDP PII risk).  Request BODIES are intentionally never logged anywhere in
# this stack; doing so would capture phone numbers and chat messages and
# would violate India's Digital Personal Data Protection Act 2023.
# ---------------------------------------------------------------------------

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "verbose": {
            "format": "{levelname} {asctime} {name} {message}",
            "style": "{",
        },
    },
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "formatter": "verbose",
            "level": "INFO",
        },
    },
    "root": {
        "handlers": ["console"],
        "level": "INFO",
    },
    "loggers": {
        # Downgrade noisy request logs to WARNING — full URLs can leak PII
        # query params (e.g. search terms containing patient names).
        "django.request": {
            "handlers": ["console"],
            "level": "WARNING",
            "propagate": False,
        },
        # Keep DB query logging off by default; enable per-session in dev
        # by setting DJANGO_DB_LOG=1 — never enable in prod (query logs
        # contain full SQL including any interpolated PII values).
        "django.db.backends": {
            "handlers": ["console"],
            "level": "WARNING",
            "propagate": False,
        },
    },
}
