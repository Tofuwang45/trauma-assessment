"""Orchestrates the full inbound voice-memo pipeline.

Steps
-----

1. Idempotency check on the WhatsApp message id.
2. Resolve + download the audio via Meta's Media API.
3. Transcode OGG/OPUS -> 16 kHz mono WAV.
4. STT (Speech-to-Text v2, chirp_2, pt-BR).
5. Branch on confidence: low -> hard-coded safe fallback, skip Gemini.
6. RAG retrieval over the seed corpus.
7. Gemini structured reply.
8. Augment reply text with explicit hotlines if escalated.
9. Publish handoff event (if escalated).
10. PII-redact the transcript and persist the turn (redacted summary only).
11. TTS -> OGG/OPUS, upload to Meta, send as native voice note.
"""

from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from trauma_assessment.config import Settings, get_settings
from trauma_assessment.storage import firestore_repo, gcs
from trauma_assessment.worker import audio, handoff, llm, pii, rag, stt, tts
from trauma_assessment.worker.whatsapp import WhatsAppClient, fetch_audio

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class InboundMessage:
    wa_message_id: str
    sender_wa_id: str
    media_id: str
    timestamp: str

    @classmethod
    def from_payload(cls, payload: dict[str, Any]) -> InboundMessage | None:
        """Pull the first audio message out of a Meta webhook payload."""

        try:
            entry = payload["entry"][0]
            value = entry["changes"][0]["value"]
            messages = value.get("messages") or []
            if not messages:
                return None
            msg = messages[0]
            if msg.get("type") != "audio":
                return None
            audio_obj = msg["audio"]
            return cls(
                wa_message_id=msg["id"],
                sender_wa_id=msg["from"],
                media_id=audio_obj["id"],
                timestamp=msg.get("timestamp", ""),
            )
        except (KeyError, IndexError, TypeError):
            return None


@dataclass
class PipelineResult:
    """Returned by :func:`process_message` so callers/tests can introspect."""

    skipped_reason: str | None = None
    transcript: str = ""
    confidence: float = 0.0
    redacted_summary: str = ""
    crisis_level: str = "none"
    needs_handoff: bool = False
    reply_text: str = ""
    elapsed_ms: int = 0


async def process_message(payload: dict[str, Any], settings: Settings | None = None) -> PipelineResult:
    settings = settings or get_settings()
    start = time.monotonic()

    inbound = InboundMessage.from_payload(payload)
    if inbound is None:
        return PipelineResult(skipped_reason="not_an_audio_message")

    # 1. idempotency
    if not firestore_repo.mark_processed_if_new(inbound.wa_message_id, settings):
        logger.info("Duplicate webhook for %s; skipping", inbound.wa_message_id)
        return PipelineResult(skipped_reason="duplicate")

    async with WhatsAppClient(settings) as wa:
        # 2. fetch audio
        ogg_bytes, metadata = await fetch_audio(inbound.media_id, wa)
        logger.info(
            "Downloaded audio %s (%d bytes, %s)",
            inbound.media_id,
            metadata.file_size,
            metadata.mime_type,
        )
        # optional scratch copy (1-day lifecycle), strictly for debug
        gcs.upload_scratch_audio(
            key=f"inbound/{inbound.wa_message_id}.ogg",
            data=ogg_bytes,
            content_type=metadata.mime_type or "audio/ogg",
            settings=settings,
        )

        # 3. transcode
        wav_bytes = await asyncio.to_thread(audio.ogg_to_wav16k_mono, ogg_bytes)

        # 4. STT
        transcript = await asyncio.to_thread(stt.transcribe_wav, wav_bytes, settings)
        logger.info(
            "STT confidence=%.2f, chars=%d",
            transcript.confidence,
            len(transcript.text),
        )

        # 5. low-confidence branch
        if stt.is_low_confidence(transcript, settings):
            reply = llm.low_confidence_reply()
            passages: list[rag.Passage] = []
        else:
            # 6. RAG
            passages = await asyncio.to_thread(rag.retrieve, transcript.text, 3, settings)
            logger.info(
                "RAG retrieved %d passages (top score=%.3f)",
                len(passages),
                passages[0].score if passages else 0.0,
            )
            # 7. Gemini
            reply = await asyncio.to_thread(
                llm.generate_reply, transcript.text, transcript.confidence, passages, settings
            )

        # 8. augment with explicit hotlines
        spoken_text = handoff.augment_reply_text(reply)

        # 9. publish handoff event if needed
        conv_id = firestore_repo.conversation_id_for(inbound.sender_wa_id)
        user_hash = firestore_repo.hash_wa_id(inbound.sender_wa_id)
        if reply.needs_handoff or reply.crisis_level == "acute":
            handoff.publish_handoff(
                handoff.build_event(conv_id, user_hash, reply),
                settings=settings,
            )

        # 10. PII redact + persist (redacted_summary only)
        redaction = await asyncio.to_thread(pii.redact, reply.redacted_summary, settings)
        turn = firestore_repo.TurnRecord(
            conversation_id=conv_id,
            turn_id=firestore_repo.new_turn_id(),
            user_wa_id_hash=user_hash,
            crisis_level=reply.crisis_level,
            needs_handoff=reply.needs_handoff,
            redacted_summary=redaction.text,
            stt_confidence=transcript.confidence,
            stt_backend=settings.stt_model,
            pii_backend=redaction.backend,
            created_at=datetime.now(UTC),
        )
        await asyncio.to_thread(firestore_repo.append_turn, turn, settings)

        # 11. TTS + upload + send
        reply_ogg = await asyncio.to_thread(tts.synthesize_ogg, spoken_text, settings)
        media_id = await wa.upload_media(reply_ogg, mime_type="audio/ogg")
        await wa.send_voice_note(to=inbound.sender_wa_id, media_id=media_id)

    elapsed_ms = int((time.monotonic() - start) * 1000)
    logger.info(
        "Pipeline complete for %s in %d ms (crisis=%s, handoff=%s)",
        inbound.wa_message_id,
        elapsed_ms,
        reply.crisis_level,
        reply.needs_handoff,
    )
    return PipelineResult(
        transcript=transcript.text,
        confidence=transcript.confidence,
        redacted_summary=redaction.text if not stt.is_low_confidence(transcript, settings) else reply.redacted_summary,
        crisis_level=reply.crisis_level,
        needs_handoff=reply.needs_handoff,
        reply_text=spoken_text,
        elapsed_ms=elapsed_ms,
    )
