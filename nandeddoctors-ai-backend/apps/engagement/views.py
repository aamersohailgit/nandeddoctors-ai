"""Engagement app views — WhatsApp Cloud API webhook receiver."""

import hashlib
import hmac
import json
import logging
import time

from django.conf import settings
from django.http import HttpResponse, JsonResponse
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.views import APIView

from apps.engagement.models import WhatsAppMessage
from apps.engagement.replies import build_reply
from apps.engagement.whatsapp_client import WhatsAppError, send_text

logger = logging.getLogger(__name__)

# Vercel Hobby kills functions at 10s. Stop starting new replies after this
# many seconds so the 200 always reaches Meta.
_REPLY_BUDGET_SECONDS = 6.0


class WhatsAppWebhookView(APIView):
    """Handles Meta WhatsApp Cloud API webhook events.

    GET  — webhook verification handshake (hub.challenge echo).
    POST — HMAC check, then save EVERY inbound message (any type) before
           anything else, then reply once per new message. Meta retries the
           same wamid on timeouts; the unique wa_message_id makes retries
           no-ops, so a message is never answered twice. Always 200 after a
           valid signature so Meta does not retry-loop on reply failures.
    """

    permission_classes = [AllowAny]
    authentication_classes = []

    def get(self, request: Request) -> HttpResponse:
        mode = request.query_params.get("hub.mode", "")
        token = request.query_params.get("hub.verify_token", "")
        challenge = request.query_params.get("hub.challenge", "")

        expected = settings.WHATSAPP_VERIFY_TOKEN
        if mode == "subscribe" and expected and hmac.compare_digest(token, expected):
            return HttpResponse(challenge, status=200, content_type="text/plain")

        logger.warning("whatsapp.webhook.handshake_failed", extra={"mode": mode})
        return HttpResponse("Forbidden", status=403, content_type="text/plain")

    def post(self, request: Request) -> JsonResponse:
        raw_body: bytes = request.body

        # --- HMAC signature verification ---
        signature_header = request.META.get("HTTP_X_HUB_SIGNATURE_256", "")
        if not self._verify_signature(raw_body, signature_header):
            logger.warning("whatsapp.webhook.invalid_signature")
            return JsonResponse({"error": "Invalid signature"}, status=403)

        try:
            payload = json.loads(raw_body)
        except (json.JSONDecodeError, ValueError):
            logger.warning("whatsapp.webhook.bad_json")
            return JsonResponse({"error": "Bad JSON"}, status=400)

        self._process_payload(payload)
        return JsonResponse({"ok": True}, status=200)

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _verify_signature(self, body: bytes, header: str) -> bool:
        app_secret = settings.WHATSAPP_APP_SECRET
        if not app_secret:
            # Fail closed. Unsigned POSTs need BOTH dev env AND an explicit
            # opt-in, so a prod deploy that forgets DJANGO_ENV stays closed.
            if settings.DJANGO_ENV == "dev" and settings.WHATSAPP_ALLOW_UNSIGNED:
                return True
            logger.error("whatsapp.webhook.app_secret_missing")
            return False
        if not header or not header.startswith("sha256="):
            return False
        expected_hex = hmac.new(app_secret.encode(), body, hashlib.sha256).hexdigest()
        provided_hex = header[len("sha256=") :]
        try:
            return hmac.compare_digest(
                bytes.fromhex(provided_hex),
                bytes.fromhex(expected_hex),
            )
        except ValueError:
            return False

    def _process_payload(self, payload: dict) -> None:
        new_messages: list[WhatsAppMessage] = []

        # 1) Save everything first.
        for entry in payload.get("entry", []):
            for change in entry.get("changes", []):
                value = change.get("value", {})
                messages = value.get("messages")
                if not messages:
                    # Delivery receipt / status update only — nothing to save
                    logger.info(
                        "whatsapp.webhook.status_only",
                        extra={"statuses_count": len(value.get("statuses", []))},
                    )
                    continue
                business_number = value.get("metadata", {}).get("display_phone_number", "")
                for msg in messages:
                    msg_id = msg.get("id", "")
                    if not msg_id:
                        continue
                    msg_type = msg.get("type", "unknown")
                    obj, created = WhatsAppMessage.objects.get_or_create(
                        wa_message_id=msg_id,
                        defaults={
                            "direction": "inbound",
                            "message_type": msg_type,
                            "from_number": msg.get("from", ""),
                            "to_number": business_number,
                            "body": _extract_text(msg),
                            "raw_payload": msg,
                        },
                    )
                    logger.info(
                        "whatsapp.message.persisted",
                        extra={"wa_message_id": msg_id, "is_new": created, "type": msg_type},
                    )
                    if created:
                        new_messages.append(obj)

        # 2) Then reply, once per newly saved message, within a time budget.
        started = time.monotonic()
        for inbound in new_messages:
            if time.monotonic() - started > _REPLY_BUDGET_SECONDS:
                logger.warning(
                    "whatsapp.reply.budget_exceeded",
                    extra={"skipped_wa_message_id": inbound.wa_message_id},
                )
                break
            self._reply(inbound)

    def _reply(self, inbound: WhatsAppMessage) -> None:
        text = build_reply(inbound)
        if not text or not inbound.from_number:
            return
        try:
            out_id = send_text(inbound.from_number, text)
        except WhatsAppError as e:
            logger.error(
                "whatsapp.reply.failed",
                extra={"in_reply_to": inbound.wa_message_id, "error": str(e)[:200]},
            )
            return
        if not out_id:
            return
        WhatsAppMessage.objects.get_or_create(
            wa_message_id=out_id,
            defaults={
                "direction": "outbound",
                "message_type": "text",
                "from_number": inbound.to_number,
                "to_number": inbound.from_number,
                "body": text,
                "raw_payload": {"in_reply_to": inbound.wa_message_id},
            },
        )
        logger.info(
            "whatsapp.reply.sent",
            extra={"wa_message_id": out_id, "in_reply_to": inbound.wa_message_id},
        )


def _extract_text(msg: dict) -> str:
    """Best-effort human-readable text for any inbound message type."""
    msg_type = msg.get("type", "")
    if msg_type == "text":
        return msg.get("text", {}).get("body", "")
    if msg_type == "button":
        return msg.get("button", {}).get("text", "")
    if msg_type == "interactive":
        inter = msg.get("interactive", {})
        reply = inter.get("button_reply") or inter.get("list_reply") or {}
        return reply.get("title", "")
    if msg_type in {"image", "video", "document"}:
        return msg.get(msg_type, {}).get("caption", "")
    if msg_type == "reaction":
        return msg.get("reaction", {}).get("emoji", "")
    return ""
