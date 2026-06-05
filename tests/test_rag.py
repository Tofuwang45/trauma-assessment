"""Tests for the chunking helper. Embedding-based retrieval is integration-only."""

from __future__ import annotations

from pathlib import Path

from trauma_assessment.worker import rag


def test_chunk_text_keeps_short_doc_in_one_chunk():
    chunks = rag.chunk_text("Olá mundo.\n\nMais um parágrafo curto.")
    assert len(chunks) == 1


def test_chunk_text_splits_long_doc():
    para = "frase. " * 200  # ~1400 chars
    chunks = rag.chunk_text(f"{para}\n\n{para}")
    assert len(chunks) >= 2
    assert all(len(c) <= rag.CHUNK_CHARS + 50 for c in chunks)


def test_load_corpus_finds_seed_files():
    root = Path(__file__).resolve().parents[1]
    entries = rag.load_corpus(root / "rag_corpus")
    sources = {src for src, _, _ in entries}
    assert "ligue_180.md" in sources
    assert "disque_100.md" in sources
    assert "unodc_trauma_protocols.md" in sources
    assert "brazilian_shelters.md" in sources


def test_render_for_prompt_handles_empty():
    assert "nenhum trecho" in rag.render_for_prompt([])
