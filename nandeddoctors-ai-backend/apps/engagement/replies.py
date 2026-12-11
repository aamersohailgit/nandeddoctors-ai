"""What the doctor WhatsApp number says back.

Kept deliberately small: one function that turns a saved inbound message into
reply text (or None for no reply). Swap the body of `build_reply` for the real
doctor flow (OTP login link, profile edits, AI agent) without touching the
webhook.
"""

from apps.engagement.models import WhatsAppMessage

_ACK = (
    "Thank you for messaging Nanded Doctors. We have received your message "
    "and our team will get back to you shortly.\n\n"
    "नांदेड डॉक्टर्स को संदेश भेजने के लिए धन्यवाद। हमें आपका संदेश मिल गया है, "
    "हमारी टीम जल्द ही आपसे संपर्क करेगी।"
)

# Types that are not a person writing to us (no reply).
_SILENT_TYPES = {"reaction", "system", "unsupported", "ephemeral"}


def build_reply(message: WhatsAppMessage) -> str | None:
    if message.message_type in _SILENT_TYPES:
        return None
    return _ACK
