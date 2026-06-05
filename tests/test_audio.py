"""Tests for the audio transcoding helpers.

These tests require ffmpeg on PATH. If it isn't installed they are skipped
rather than failed - the helper raises a clear AudioError at runtime.
"""

from __future__ import annotations

import shutil
import wave
from io import BytesIO

import pytest

from trauma_assessment.worker import audio


def _ffmpeg_available() -> bool:
    return shutil.which("ffmpeg") is not None


@pytest.fixture
def ogg_silence() -> bytes:
    """Generate a 0.5-second OGG/OPUS mono buffer via ffmpeg's lavfi anullsrc."""

    if not _ffmpeg_available():
        pytest.skip("ffmpeg not installed")
    import subprocess

    proc = subprocess.run(
        [
            "ffmpeg",
            "-hide_banner",
            "-loglevel",
            "error",
            "-f",
            "lavfi",
            "-i",
            "anullsrc=r=16000:cl=mono",
            "-t",
            "0.5",
            "-c:a",
            "libopus",
            "-f",
            "ogg",
            "pipe:1",
        ],
        capture_output=True,
        check=False,
    )
    if proc.returncode != 0:
        pytest.skip(f"ffmpeg cannot synthesise opus silence: {proc.stderr.decode()[:200]}")
    return proc.stdout


def test_ogg_to_wav_returns_16khz_mono_pcm(ogg_silence: bytes):
    wav = audio.ogg_to_wav16k_mono(ogg_silence)
    with wave.open(BytesIO(wav), "rb") as wf:
        assert wf.getnchannels() == 1
        assert wf.getframerate() == 16_000
        assert wf.getsampwidth() == 2  # 16-bit


def test_empty_buffer_raises():
    with pytest.raises(audio.AudioError):
        audio.ogg_to_wav16k_mono(b"")


def test_probe_duration_seconds_handles_bad_input():
    assert audio.probe_duration_seconds(b"not a wav") == 0.0


def test_to_ogg_opus_roundtrip(ogg_silence: bytes):
    wav = audio.ogg_to_wav16k_mono(ogg_silence)
    out = audio.to_ogg_opus_mono(wav)
    assert out[:4] == b"OggS"
