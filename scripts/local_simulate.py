"""Run the inbound voice pipeline against a local OGG/OPUS file.

This script skips Meta entirely:

* Reads the audio bytes from disk.
* Transcodes -> 16 kHz mono WAV.
* Runs STT, RAG, Gemini, augmentation, PII redaction, and TTS.
* Writes the synthesised reply to ``out/reply.ogg``.

It still uses the real Google APIs, so you need application-default
credentials set up (``gcloud auth application-default login``) and the
``vectors.json`` RAG index built (``python scripts/build_rag_index.py``).

Usage:

    python scripts/local_simulate.py path/to/sample.ogg
"""

from __future__ import annotations

import json
import logging
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src"))

from trauma_assessment.config import get_settings  # noqa: E402
from trauma_assessment.worker import audio, handoff, llm, pii, rag, stt, tts  # noqa: E402


def main(argv: list[str]) -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    if len(argv) != 2:
        print("usage: python scripts/local_simulate.py <audio.ogg>", file=sys.stderr)
        return 2

    settings = get_settings()
    ogg_path = Path(argv[1])
    if not ogg_path.exists():
        print(f"audio file not found: {ogg_path}", file=sys.stderr)
        return 2

    out_dir = REPO_ROOT / "out"
    out_dir.mkdir(exist_ok=True)

    print(f"==> Loading audio: {ogg_path}")
    ogg_bytes = ogg_path.read_bytes()

    print("==> Transcoding OGG/OPUS -> 16kHz mono WAV")
    wav_bytes = audio.ogg_to_wav16k_mono(ogg_bytes)
    duration = audio.probe_duration_seconds(wav_bytes)
    print(f"    duration: {duration:.2f}s, wav bytes: {len(wav_bytes)}")

    print("==> Running Speech-to-Text v2 (chirp_2, pt-BR)")
    transcript = stt.transcribe_wav(wav_bytes, settings)
    print(f"    confidence: {transcript.confidence:.2f}")
    print(f"    text: {transcript.text!r}")

    if stt.is_low_confidence(transcript, settings):
        print("==> Low-confidence transcript - using safe fallback reply (skipping Gemini)")
        reply = llm.low_confidence_reply()
        passages: list[rag.Passage] = []
    else:
        print("==> Retrieving RAG passages")
        passages = rag.retrieve(transcript.text, top_k=3, settings=settings)
        for p in passages:
            print(f"    - {p.source} chunk {p.chunk_id} (score {p.score:.3f})")

        print("==> Calling Gemini for structured trauma-informed reply")
        reply = llm.generate_reply(transcript.text, transcript.confidence, passages, settings)

    print("==> Gemini reply (structured):")
    print(json.dumps(reply.to_dict(), ensure_ascii=False, indent=2))

    spoken_text = handoff.augment_reply_text(reply)
    if spoken_text != reply.reply_text:
        print("==> Augmented spoken text with explicit hotlines:")
        print(f"    {spoken_text!r}")

    redaction = pii.redact(reply.redacted_summary, settings)
    print(f"==> Redaction backend: {redaction.backend}")
    print(f"    summary persisted: {redaction.text!r}")

    print("==> Synthesising voice note with Cloud TTS")
    reply_audio = tts.synthesize_ogg(spoken_text, settings)
    out_path = out_dir / "reply.ogg"
    out_path.write_bytes(reply_audio)
    print(f"==> Wrote {len(reply_audio)} bytes to {out_path}")

    if reply.needs_handoff or reply.crisis_level == "acute":
        print(f"==> [HANDOFF] crisis_level={reply.crisis_level} would publish to {settings.pubsub_handoff_topic_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
