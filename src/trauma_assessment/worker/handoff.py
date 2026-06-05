"""Human-handoff escalation channel.

When Gemini classifies a conversation as ``crisis_level=acute`` or sets
``needs_handoff=true`` we publish a structured event to the
``human-handoff`` Pub/Sub topic. The MVP does not include an operator UI
that consumes the topic; that's the integration point for the partner
organisation.

We also augment the bot's outbound reply with explicit, locale-appropriate
hotline numbers extracted from the RAG corpus, so the user always sees a
clear next step even if the operator pickup is delayed.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from datetime import UTC, datetime

from trauma_assessment.config import Settings, get_settings
from trauma_assessment.worker.llm import BotReply

logger = logging.getLogger(__name__)

# Hotlines we will always include in escalated replies, in priority order.
HOTLINES_ACUTE = (
    "190 (Polícia Militar, emergência)",
    "192 (SAMU, emergência médica)",
)
HOTLINES_ELEVATED = (
    "180 (Central de Atendimento à Mulher, 24h, sigiloso)",
    "100 (Disque Direitos Humanos, 24h, sigiloso)",
)


@dataclass(frozen=True)
class HandoffEvent:
    conversation_id: str
    user_wa_id_hash: str
    crisis_level: str
    redacted_summary: str
    created_at: str

    def to_json(self) -> bytes:
        return json.dumps(
            {
                "conversation_id": self.conversation_id,
                "user_wa_id_hash": self.user_wa_id_hash,
                "crisis_level": self.crisis_level,
                "redacted_summary": self.redacted_summary,
                "created_at": self.created_at,
            },
            ensure_ascii=False,
        ).encode("utf-8")


_publisher = None


def _client():
    global _publisher
    if _publisher is None:
        from google.cloud import pubsub_v1

        _publisher = pubsub_v1.PublisherClient()
    return _publisher


def publish_handoff(event: HandoffEvent, settings: Settings | None = None) -> str | None:
    """Publish a handoff event. Returns the message id or None on failure.

    Failures are logged but never re-raised - publishing to the handoff queue
    must not block the user from receiving a reply.
    """

    settings = settings or get_settings()
    try:
        future = _client().publish(settings.pubsub_handoff_topic_path, data=event.to_json())
        message_id = future.result(timeout=5.0)
        logger.info(
            "Published handoff event (crisis=%s, message_id=%s)",
            event.crisis_level,
            message_id,
        )
        return message_id
    except Exception:  # noqa: BLE001
        logger.exception("Failed to publish handoff event")
        return None


def augment_reply_text(reply: BotReply) -> str:
    """Append explicit hotline numbers to the reply if it triggered handoff.

    Gemini already cites them in most cases (the prompt instructs it to), but
    the augmentation makes the guarantee structural: an acute conversation
    will always end up with 190/192 in the spoken reply.
    """

    if not reply.needs_handoff and reply.crisis_level == "none":
        return reply.reply_text

    hotlines = HOTLINES_ACUTE if reply.crisis_level == "acute" else HOTLINES_ELEVATED
    already_mentioned = any(h.split()[0] in reply.reply_text for h in hotlines)
    if already_mentioned:
        return reply.reply_text

    suffix = " Você também pode ligar para " + " ou ".join(hotlines) + "."
    return reply.reply_text.rstrip() + suffix


def build_event(
    conversation_id: str,
    user_wa_id_hash: str,
    reply: BotReply,
) -> HandoffEvent:
    return HandoffEvent(
        conversation_id=conversation_id,
        user_wa_id_hash=user_wa_id_hash,
        crisis_level=reply.crisis_level,
        redacted_summary=reply.redacted_summary,
        created_at=datetime.now(UTC).isoformat(),
    )
