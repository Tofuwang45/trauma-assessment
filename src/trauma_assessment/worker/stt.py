"""Speech-to-Text v2 wrapper.

We use Google Cloud Speech-to-Text v2 with the ``chirp_2`` model in
``southamerica-east1`` and ``pt-BR``. The recognizer is referenced as the
ad-hoc ``_`` recognizer (per-request inline config), which avoids the need to
pre-create a Recognizer resource for the MVP.

The returned :class:`Transcript` carries the joined text plus the lowest
per-word confidence we saw, so the pipeline can fall back gracefully on low
quality audio rather than hallucinating an answer to a distressed user.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

from trauma_assessment.config import Settings, get_settings

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Transcript:
    text: str
    confidence: float

    @property
    def is_empty(self) -> bool:
        return not self.text.strip()


class STTError(RuntimeError):
    """Raised when STT fails or returns an unparseable response."""


_client = None  # google.cloud.speech_v2.SpeechClient | None


def _get_client(settings: Settings):
    global _client
    if _client is None:
        from google.api_core.client_options import ClientOptions
        from google.cloud import speech_v2

        endpoint = f"{settings.stt_recognizer_location}-speech.googleapis.com"
        _client = speech_v2.SpeechClient(client_options=ClientOptions(api_endpoint=endpoint))
    return _client


def transcribe_wav(wav_bytes: bytes, settings: Settings | None = None) -> Transcript:
    """Transcribe a 16 kHz mono LINEAR16 WAV buffer to pt-BR text.

    Returns an empty :class:`Transcript` if the API recognises silence; raises
    :class:`STTError` for transport-level failures.
    """

    settings = settings or get_settings()
    if not wav_bytes:
        raise STTError("empty wav buffer")

    from google.cloud.speech_v2.types import cloud_speech

    client = _get_client(settings)
    recognizer = f"{settings.stt_recognizer_parent}/recognizers/_"

    config = cloud_speech.RecognitionConfig(
        auto_decoding_config=cloud_speech.AutoDetectDecodingConfig(),
        language_codes=[settings.stt_language_code],
        model=settings.stt_model,
        features=cloud_speech.RecognitionFeatures(
            enable_automatic_punctuation=True,
            profanity_filter=False,
        ),
    )
    request = cloud_speech.RecognizeRequest(
        recognizer=recognizer,
        config=config,
        content=wav_bytes,
    )
    try:
        response = client.recognize(request=request)
    except Exception as exc:  # noqa: BLE001
        raise STTError(f"speech.recognize failed: {exc}") from exc

    pieces: list[str] = []
    min_confidence = 1.0
    saw_alternative = False
    for result in response.results:
        if not result.alternatives:
            continue
        alt = result.alternatives[0]
        saw_alternative = True
        if alt.transcript:
            pieces.append(alt.transcript.strip())
        if alt.confidence:
            min_confidence = min(min_confidence, alt.confidence)

    if not saw_alternative:
        return Transcript(text="", confidence=0.0)

    text = " ".join(p for p in pieces if p).strip()
    # If we got text but no per-alternative confidence (chirp_2 sometimes
    # omits it), assume "good enough to try" so we don't false-alarm.
    confidence = min_confidence if min_confidence < 1.0 else 0.95
    return Transcript(text=text, confidence=confidence)


def is_low_confidence(transcript: Transcript, settings: Settings | None = None) -> bool:
    """Return True if the transcript should trigger a fallback to the user."""

    settings = settings or get_settings()
    return transcript.is_empty or transcript.confidence < settings.stt_confidence_threshold
