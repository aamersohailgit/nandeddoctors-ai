"""Serializers for users app — DPDP export and profile endpoints."""

import logging

from rest_framework import serializers

from .models import PatientProfile

logger = logging.getLogger(__name__)


class PatientProfileSerializer(serializers.ModelSerializer):
    """Read serializer for GET /api/v1/me/."""

    class Meta:
        model = PatientProfile
        fields = [
            "id",
            "full_name",
            "preferred_language",
            "created_at",
            "deleted_at",
        ]
        read_only_fields = fields
        # phone_e164 intentionally excluded from the basic profile response
        # to minimise PII surface. It is included in the full export below.


class PatientProfileExportSerializer(serializers.ModelSerializer):
    """Full DPDP data-export serializer for GET /api/v1/me/export/.

    Includes the user's own chat history. ChatSession / ChatMessage are not
    yet implemented in apps.chat (that's a separate phase); they are returned
    as empty lists until the chat persistence layer is built.

    TODO: once apps.chat.models.ChatSession and ChatMessage exist, replace
    the stub properties below with proper nested serializers and add
    select_related / prefetch_related to the export view queryset.
    """

    phone_e164 = serializers.CharField(read_only=True)
    chat_sessions = serializers.SerializerMethodField()

    class Meta:
        model = PatientProfile
        fields = [
            "id",
            "full_name",
            "phone_e164",
            "preferred_language",
            "created_at",
            "deleted_at",
            "chat_sessions",
        ]
        read_only_fields = fields

    def get_chat_sessions(self, obj: PatientProfile) -> list:
        """Return chat session data for this user.

        TODO (chat-persistence phase): query ChatSession.objects
        .filter(user=obj.user).prefetch_related('messages') and serialise
        each session with its messages. Returning [] until that model exists.
        """
        # Attempt a real lookup if the chat models are available.
        try:
            from apps.chat.models import ChatSession  # noqa: PLC0415

            sessions = ChatSession.objects.filter(user=obj.user).prefetch_related(
                "messages"
            )
            return _serialize_chat_sessions(sessions)
        except (ImportError, Exception):
            # Chat models not yet implemented — return stub.
            logger.info(
                "chat.export.stub",
                extra={"profile_id": str(obj.id)},
            )
            return []


def _serialize_chat_sessions(sessions) -> list:
    """Minimal inline serialisation of chat sessions + messages."""
    result = []
    for session in sessions:
        messages = []
        for msg in session.messages.all():
            messages.append(
                {
                    "id": str(msg.id),
                    "role": getattr(msg, "role", None),
                    "created_at": msg.created_at.isoformat()
                    if hasattr(msg, "created_at")
                    else None,
                }
            )
        result.append(
            {
                "id": str(session.id),
                "created_at": session.created_at.isoformat()
                if hasattr(session, "created_at")
                else None,
                "messages": messages,
            }
        )
    return result
