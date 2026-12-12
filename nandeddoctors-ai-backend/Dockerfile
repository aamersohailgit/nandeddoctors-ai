# syntax=docker/dockerfile:1.7

# ────────────────────────────────────────────────────────────────
# Stage 1 — base: shared system deps
# Python 3.13 matches Vercel Python runtime — don't use 3.14 here
# because some wheels aren't published for it yet
# ────────────────────────────────────────────────────────────────
FROM python:3.13-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

RUN apt-get update && apt-get install -y --no-install-recommends \
      build-essential \
      libpq-dev \
      curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# ────────────────────────────────────────────────────────────────
# Stage 2 — deps: install Python deps in a layer we can cache
# ────────────────────────────────────────────────────────────────
FROM base AS deps
COPY pyproject.toml ./
COPY requirements*.txt ./

# Prefer requirements.txt if present (faster, deterministic)
# Otherwise derive from pyproject.toml via pip install .
RUN if [ -f requirements.txt ]; then \
      pip install -r requirements.txt ; \
    else \
      pip install 'Django~=5.2' djangorestframework drf-spectacular \
                  'psycopg[binary]' python-dotenv dj-database-url \
                  django-cors-headers 'djangorestframework-simplejwt[crypto]' ; \
    fi

# ────────────────────────────────────────────────────────────────
# Stage 3 — dev: hot-reload via Django runserver
# ────────────────────────────────────────────────────────────────
FROM base AS dev
ENV DJANGO_DEBUG=True

COPY --from=deps /usr/local/lib/python3.13/site-packages /usr/local/lib/python3.13/site-packages
COPY --from=deps /usr/local/bin /usr/local/bin
COPY . .
# Test deps for in-container pytest (dev image only; prod/Vercel skip them)
RUN pip install --no-cache-dir -r requirements-dev.txt

EXPOSE 8000
# runserver has built-in auto-reload; no need for watchdog
CMD ["python", "manage.py", "runserver", "0.0.0.0:8000"]

# ────────────────────────────────────────────────────────────────
# Stage 4 — prod: gunicorn, non-root, collected statics
# Prod is for alternative deploys; Vercel uses the WSGI config directly
# ────────────────────────────────────────────────────────────────
FROM base AS prod
ENV DJANGO_DEBUG=False

RUN pip install gunicorn

COPY --from=deps /usr/local/lib/python3.13/site-packages /usr/local/lib/python3.13/site-packages
COPY --from=deps /usr/local/bin /usr/local/bin
COPY . .

RUN python manage.py collectstatic --noinput || true

# Non-root user
RUN groupadd -r app && useradd -r -g app app \
    && chown -R app:app /app
USER app

EXPOSE 8000
# Tune workers/timeouts in deployment; these are conservative defaults
CMD ["gunicorn", "config.wsgi:application", \
     "--bind", "0.0.0.0:8000", \
     "--workers", "2", \
     "--timeout", "60", \
     "--access-logfile", "-"]
