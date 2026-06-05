"""ffmpeg-based audio transcoding helpers.

WhatsApp voice notes arrive as single-channel OGG/OPUS. Google's Speech-to-Text
v2 prefers a deterministic encoding for inline requests, so we transcode to
16 kHz, 16-bit mono PCM WAV in memory before passing it to STT.

We use ``ffmpeg`` via subprocess (no ffmpeg-python state) so the helper is
trivial to mock in tests and works on Cloud Run images that already ship with
ffmpeg installed via the Dockerfile.
"""

from __future__ import annotations

import logging
import shutil
import subprocess
from typing import Final

logger = logging.getLogger(__name__)

FFMPEG_BIN: Final[str] = shutil.which("ffmpeg") or "ffmpeg"

# Speech-to-Text v2 wants 16 kHz mono LINEAR16 for chirp_2 inline requests.
STT_SAMPLE_RATE_HZ: Final[int] = 16_000


class AudioError(RuntimeError):
    """Raised when ffmpeg fails to transcode an audio buffer."""


def _run_ffmpeg(args: list[str], stdin_data: bytes) -> bytes:
    """Run ffmpeg with ``stdin_data`` and return stdout."""

    cmd = [FFMPEG_BIN, "-hide_banner", "-loglevel", "error", *args]
    try:
        proc = subprocess.run(  # noqa: S603 - trusted args, controlled input
            cmd,
            input=stdin_data,
            capture_output=True,
            check=False,
        )
    except FileNotFoundError as exc:
        raise AudioError(
            "ffmpeg binary not found; install ffmpeg or add it to the container image"
        ) from exc
    if proc.returncode != 0:
        raise AudioError(
            f"ffmpeg failed (rc={proc.returncode}): {proc.stderr.decode('utf-8', errors='replace')[:500]}"
        )
    return proc.stdout


def ogg_to_wav16k_mono(ogg_bytes: bytes) -> bytes:
    """Transcode WhatsApp OGG/OPUS to 16 kHz mono 16-bit PCM WAV."""

    if not ogg_bytes:
        raise AudioError("empty audio payload")
    return _run_ffmpeg(
        [
            "-i",
            "pipe:0",
            "-ac",
            "1",
            "-ar",
            str(STT_SAMPLE_RATE_HZ),
            "-f",
            "wav",
            "-acodec",
            "pcm_s16le",
            "pipe:1",
        ],
        ogg_bytes,
    )


def to_ogg_opus_mono(audio_bytes: bytes) -> bytes:
    """Re-encode any input into a 16 kHz mono OGG/OPUS stream.

    Cloud TTS already returns ``OGG_OPUS`` for Chirp3-HD voices, so this is
    primarily a safety net / passthrough validator used by the outbound path
    and the local simulator.
    """

    if not audio_bytes:
        raise AudioError("empty audio payload")
    return _run_ffmpeg(
        [
            "-i",
            "pipe:0",
            "-ac",
            "1",
            "-ar",
            str(STT_SAMPLE_RATE_HZ),
            "-c:a",
            "libopus",
            "-b:a",
            "32k",
            "-application",
            "voip",
            "-f",
            "ogg",
            "pipe:1",
        ],
        audio_bytes,
    )


def probe_duration_seconds(wav_bytes: bytes) -> float:
    """Best-effort duration probe of a PCM WAV buffer (no external deps).

    Used only for logging / minor decisions; STT works regardless of duration.
    Returns 0.0 if the header cannot be parsed.
    """

    try:
        import wave
        from io import BytesIO

        with wave.open(BytesIO(wav_bytes), "rb") as wf:
            frames = wf.getnframes()
            rate = wf.getframerate()
            return frames / float(rate) if rate else 0.0
    except Exception:  # noqa: BLE001
        return 0.0
