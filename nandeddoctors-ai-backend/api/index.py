"""Vercel Python entry point — re-exports the Django ASGI application."""

import os

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

from config.asgi import application  # noqa: E402

# Vercel Python runtime looks for `app` or `handler` at module level.
app = application
handler = application
