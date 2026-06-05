"""Tests for the end-to-end pipeline with every external service mocked."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime

import pytest

from trauma_assessment.storage import firestore_repo
from trauma_assessment.worker import handoff, llm, pii, pipeline, rag, stt, tts
from trauma_assessment.worker.whatsapp import MediaMetadata


def test_inbound_message_from_payload(sample_webhook_payload):
    msg = pipeline.InboundMessage.from_payload(sample_webhook_payload)
    assert msg is not None
    assert msg.wa_message_id == "wamid.TESTMESSAGEID"
    assert msg.sender_wa_id == "5511988887777"
    assert msg.media_id == "MEDIA_ID_123"


def test_inbound_message_returns_none_for_non_audio():
    payload = {
        "entry": [
            {
                "changes": [
                    {
                        "value": {
                            "messages": [
                                {
                                    "id": "wamid.text",
                                    "from": "5511",
                                    "type": "text",
                                    "text": {"body": "oi"},
                                }
                            ]
                        }
                    }
                ]
            }
        ]
    }
    assert pipeline.InboundMessage.from_payload(payload) is None


def test_inbound_message_returns_none_for_no_messages():
    assert pipeline.InboundMessage.from_payload({"entry": []}) is None


def _install_mocks(monkeypatch: pytest.MonkeyPatch, bot_reply: llm.BotReply):
    """Wire every external dependency to a deterministic stub."""

    monkeypatch.setattr(firestore_repo, "mark_processed_if_new", lambda *_a, **_k: True)
    monkeypatch.setattr(firestore_repo, "append_turn", lambda *_a, **_k: None)

    async def fake_fetch_audio(media_id, client):  # noqa: ANN001
        return b"OggS-fake-bytes", MediaMetadata(
            url="https://example/", mime_type="audio/ogg", sha256="x", file_size=10, media_id=media_id
        )

    monkeypatch.setattr(pipeline, "fetch_audio", fake_fetch_audio)

    class FakeWAClient:
        def __init__(self, *_a, **_k):
            self.sent: list[tuple[str, str]] = []
            self.uploaded: list[bytes] = []

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_a):
            return None

        async def upload_media(self, data, mime_type="audio/ogg"):
            self.uploaded.append(data)
            return "outbound-media-id"

        async def send_voice_note(self, to, media_id):
            self.sent.append((to, media_id))
            return {"messages": [{"id": "out-id"}]}

        async def send_text(self, to, text):
            return {"messages": [{"id": "out-id"}]}

    monkeypatch.setattr(pipeline, "WhatsAppClient", FakeWAClient)
    monkeypatch.setattr(pipeline.audio, "ogg_to_wav16k_mono", lambda b: b"RIFF-wav")
    monkeypatch.setattr(
        stt,
        "transcribe_wav",
        lambda wav, settings=None: stt.Transcript(text="me ajuda, estou com medo", confidence=0.92),
    )
    monkeypatch.setattr(rag, "retrieve", lambda q, top_k=3, settings=None: [])
    monkeypatch.setattr(llm, "generate_reply", lambda *a, **k: bot_reply)
    monkeypatch.setattr(pii, "redact", lambda text, settings=None: pii.RedactionResult(text=text, backend="fallback"))
    monkeypatch.setattr(tts, "synthesize_ogg", lambda text, settings=None: b"OggS-reply")

    published = []
    monkeypatch.setattr(handoff, "publish_handoff", lambda event, settings=None: (published.append(event) or "msgid"))
    return published


def test_pipeline_happy_path_no_handoff(monkeypatch, sample_webhook_payload):
    reply = llm.BotReply(
        reply_text="Estou aqui. Você não está sozinha.",
        crisis_level="none",
        needs_handoff=False,
        redacted_summary="Pessoa busca apoio.",
    )
    published = _install_mocks(monkeypatch, reply)

    result = asyncio.run(pipeline.process_message(sample_webhook_payload))

    assert result.skipped_reason is None
    assert result.crisis_level == "none"
    assert result.needs_handoff is False
    assert "Estou aqui" in result.reply_text
    assert published == []  # no handoff


def test_pipeline_publishes_handoff_on_acute(monkeypatch, sample_webhook_payload):
    reply = llm.BotReply(
        reply_text="Ouço que você está em risco. Ligue 190 agora.",
        crisis_level="acute",
        needs_handoff=True,
        redacted_summary="Risco iminente relatado.",
    )
    published = _install_mocks(monkeypatch, reply)

    result = asyncio.run(pipeline.process_message(sample_webhook_payload))

    assert result.crisis_level == "acute"
    assert result.needs_handoff is True
    assert len(published) == 1
    event = published[0]
    assert event.crisis_level == "acute"
    # User wa_id must NOT appear raw in the event - only its hash.
    assert "5511988887777" not in event.redacted_summary
    assert event.user_wa_id_hash != "5511988887777"


def test_pipeline_appends_hotlines_when_missing(monkeypatch, sample_webhook_payload):
    reply = llm.BotReply(
        reply_text="Entendo. Você não está sozinha.",  # no hotline mentioned
        crisis_level="elevated",
        needs_handoff=True,
        redacted_summary="Mulher relata violência.",
    )
    _install_mocks(monkeypatch, reply)

    result = asyncio.run(pipeline.process_message(sample_webhook_payload))

    assert "180" in result.reply_text or "100" in result.reply_text


def test_pipeline_low_confidence_short_circuits_llm(monkeypatch, sample_webhook_payload):
    monkeypatch.setattr(firestore_repo, "mark_processed_if_new", lambda *_a, **_k: True)
    monkeypatch.setattr(firestore_repo, "append_turn", lambda *_a, **_k: None)

    async def fake_fetch_audio(media_id, client):  # noqa: ANN001
        return b"OggS-fake-bytes", MediaMetadata(
            url="https://example/", mime_type="audio/ogg", sha256="x", file_size=10, media_id=media_id
        )

    monkeypatch.setattr(pipeline, "fetch_audio", fake_fetch_audio)

    class FakeWAClient:
        def __init__(self, *_a, **_k):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_a):
            return None

        async def upload_media(self, data, mime_type="audio/ogg"):
            return "outbound-media-id"

        async def send_voice_note(self, to, media_id):
            return {}

    monkeypatch.setattr(pipeline, "WhatsAppClient", FakeWAClient)
    monkeypatch.setattr(pipeline.audio, "ogg_to_wav16k_mono", lambda b: b"RIFF-wav")
    monkeypatch.setattr(
        stt,
        "transcribe_wav",
        lambda wav, settings=None: stt.Transcript(text="", confidence=0.0),
    )

    called = []
    monkeypatch.setattr(llm, "generate_reply", lambda *a, **k: called.append(1) or None)
    monkeypatch.setattr(pii, "redact", lambda text, settings=None: pii.RedactionResult(text=text, backend="fallback"))
    monkeypatch.setattr(tts, "synthesize_ogg", lambda text, settings=None: b"OggS-reply")
    monkeypatch.setattr(handoff, "publish_handoff", lambda *a, **k: None)

    result = asyncio.run(pipeline.process_message(sample_webhook_payload))

    assert called == []  # generate_reply not invoked
    assert "não consegui entender" in result.reply_text.lower()


def test_pipeline_skips_duplicate(monkeypatch, sample_webhook_payload):
    monkeypatch.setattr(firestore_repo, "mark_processed_if_new", lambda *_a, **_k: False)
    # Nothing else should be called - mark_processed_if_new short-circuits.

    result = asyncio.run(pipeline.process_message(sample_webhook_payload))
    assert result.skipped_reason == "duplicate"


def test_handoff_augmentation_skips_when_already_mentioned():
    reply = llm.BotReply(
        reply_text="Por favor ligue 190 imediatamente.",
        crisis_level="acute",
        needs_handoff=True,
        redacted_summary="x",
    )
    assert handoff.augment_reply_text(reply) == reply.reply_text


def test_handoff_event_roundtrip_json():
    event = handoff.HandoffEvent(
        conversation_id="conv_abc",
        user_wa_id_hash="HASH",
        crisis_level="acute",
        redacted_summary="resumo sem PII",
        created_at=datetime.now(UTC).isoformat(),
    )
    import json

    parsed = json.loads(event.to_json())
    assert parsed["conversation_id"] == "conv_abc"
    assert parsed["crisis_level"] == "acute"
