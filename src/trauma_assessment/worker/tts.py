"""Text-to-Speech via Google Cloud TTS.

We use a ``pt-BR-Chirp3-HD-*`` voice and ask for ``OGG_OPUS`` output at 16 kHz
mono - the exact format WhatsApp expects for native voice notes, so the
message renders with the waveform/play-head UI instead of as a generic file
attachment.
"""

from __future__ import annotations

import logging

from trauma_assessment.config import Settings, get_settings

logger = logging.getLogger(__name__)

# Cloud TTS hard-caps a single synthesis request at 5000 chars; the bot's
# reply is far shorter but we still defend against runaway responses.
MAX_TEXT_CHARS = 4500


class TTSError(RuntimeError):
    pass


_client = None


def _get_client():
    global _client
    if _client is None:
        from google.cloud import texttospeech

        _client = texttospeech.TextToSpeechClient()
    return _client


def synthesize_ogg(text: str, settings: Settings | None = None) -> bytes:
    """Synthesize ``text`` to OGG/OPUS mono 16 kHz suitable for WhatsApp."""

    if not text or not text.strip():
        raise TTSError("empty text")
    if len(text) > MAX_TEXT_CHARS:
        text = text[:MAX_TEXT_CHARS]
        logger.warning("TTS input truncated to %d chars", MAX_TEXT_CHARS)

    settings = settings or get_settings()
    from google.cloud import texttospeech

    client = _get_client()
    synthesis_input = texttospeech.SynthesisInput(text=text)
    voice = texttospeech.VoiceSelectionParams(
        language_code=settings.tts_language_code,
        name=settings.tts_voice_name,
    )
    audio_config = texttospeech.AudioConfig(
        audio_encoding=texttospeech.AudioEncoding.OGG_OPUS,
        sample_rate_hertz=16_000,
        speaking_rate=1.0,
        pitch=0.0,
    )

    try:
        response = client.synthesize_speech(
            input=synthesis_input,
            voice=voice,
            audio_config=audio_config,
        )
    except Exception as exc:  # noqa: BLE001
        raise TTSError(f"text-to-speech failed: {exc}") from exc

    if not response.audio_content:
        raise TTSError("text-to-speech returned empty audio_content")
    return response.audio_content
