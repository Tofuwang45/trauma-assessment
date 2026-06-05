"""Retrieval-Augmented Generation for the trauma_assessment bot.

We deliberately keep this dead simple for the MVP:

* The seed corpus in ``rag_corpus/`` is embedded once at build time by
  :mod:`scripts.build_rag_index` and the resulting vectors are stored in
  ``vectors.json`` next to this module (or wherever ``VECTORS_PATH`` env points).
* At runtime the worker loads the JSON file into memory and does a brute-force
  cosine similarity over the (small) corpus. With four short docs this is
  microseconds and avoids the operational cost of Vertex AI Vector Search.

When the corpus grows past a few hundred chunks, swap this module for
``aiplatform.MatchingEngineIndex`` without changing the public API:
:func:`retrieve` returns ``list[Passage]``.
"""

from __future__ import annotations

import functools
import json
import logging
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Final

import numpy as np

from trauma_assessment.config import Settings, get_settings

logger = logging.getLogger(__name__)

REPO_ROOT: Final[Path] = Path(__file__).resolve().parents[3]
DEFAULT_VECTORS_PATH: Final[Path] = REPO_ROOT / "vectors.json"
DEFAULT_CORPUS_DIR: Final[Path] = REPO_ROOT / "rag_corpus"

# Soft chunking: split each markdown doc into ~chunk_chars windows on
# paragraph boundaries.
CHUNK_CHARS: Final[int] = 900
CHUNK_OVERLAP: Final[int] = 150


@dataclass(frozen=True)
class Passage:
    source: str
    chunk_id: int
    text: str
    score: float = 0.0


def chunk_text(text: str, chunk_chars: int = CHUNK_CHARS, overlap: int = CHUNK_OVERLAP) -> list[str]:
    """Split markdown into overlapping chunks on paragraph boundaries."""

    paragraphs = [p.strip() for p in text.split("\n\n") if p.strip()]
    chunks: list[str] = []
    buf = ""
    for para in paragraphs:
        if len(buf) + len(para) + 2 <= chunk_chars:
            buf = f"{buf}\n\n{para}".strip()
        else:
            if buf:
                chunks.append(buf)
            if len(para) <= chunk_chars:
                buf = para
            else:
                # Hard split long paragraphs.
                for i in range(0, len(para), chunk_chars - overlap):
                    chunks.append(para[i : i + chunk_chars])
                buf = ""
    if buf:
        chunks.append(buf)
    return chunks


def load_corpus(corpus_dir: Path = DEFAULT_CORPUS_DIR) -> list[tuple[str, int, str]]:
    """Yield ``(source, chunk_id, text)`` for every chunk of every doc."""

    entries: list[tuple[str, int, str]] = []
    for path in sorted(corpus_dir.glob("*.md")):
        for idx, chunk in enumerate(chunk_text(path.read_text(encoding="utf-8"))):
            entries.append((path.name, idx, chunk))
    return entries


def embed_texts(texts: list[str], settings: Settings | None = None) -> list[list[float]]:
    """Embed a batch of texts with Vertex AI text-embedding-005."""

    settings = settings or get_settings()
    from google import genai
    from google.genai import types

    client = genai.Client(
        vertexai=True,
        project=settings.gcp_project,
        location=settings.vertex_location,
    )
    response = client.models.embed_content(
        model=settings.embedding_model,
        contents=texts,
        config=types.EmbedContentConfig(task_type="RETRIEVAL_DOCUMENT"),
    )
    return [list(e.values) for e in response.embeddings]


def embed_query(text: str, settings: Settings | None = None) -> list[float]:
    settings = settings or get_settings()
    from google import genai
    from google.genai import types

    client = genai.Client(
        vertexai=True,
        project=settings.gcp_project,
        location=settings.vertex_location,
    )
    response = client.models.embed_content(
        model=settings.embedding_model,
        contents=[text],
        config=types.EmbedContentConfig(task_type="RETRIEVAL_QUERY"),
    )
    return list(response.embeddings[0].values)


# ---------------------------------------------------------------------------
# Index file format
#
# vectors.json := {
#   "model": "text-embedding-005",
#   "items": [
#     {"source": "...", "chunk_id": 0, "text": "...", "embedding": [..]},
#     ...
#   ]
# }
# ---------------------------------------------------------------------------


def build_index(corpus_dir: Path = DEFAULT_CORPUS_DIR, out_path: Path = DEFAULT_VECTORS_PATH) -> int:
    """Embed the seed corpus and write the index JSON. Returns chunk count."""

    settings = get_settings()
    chunks = load_corpus(corpus_dir)
    if not chunks:
        raise FileNotFoundError(f"No markdown files found in {corpus_dir}")
    texts = [c[2] for c in chunks]
    logger.info("Embedding %d chunks from %s", len(texts), corpus_dir)
    embeddings = embed_texts(texts, settings)
    items = [
        {"source": src, "chunk_id": cid, "text": text, "embedding": emb}
        for (src, cid, text), emb in zip(chunks, embeddings, strict=True)
    ]
    payload = {"model": settings.embedding_model, "items": items}
    out_path.write_text(json.dumps(payload), encoding="utf-8")
    return len(items)


@functools.lru_cache(maxsize=1)
def _load_index(path: str) -> tuple[np.ndarray, list[Passage]]:
    """Load and cache the JSON index as ``(matrix, passages)``.

    The matrix is L2-normalised so dot product == cosine similarity.
    """

    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(
            f"RAG index not found at {p}. Run `python scripts/build_rag_index.py` first."
        )
    raw = json.loads(p.read_text(encoding="utf-8"))
    items = raw["items"]
    matrix = np.asarray([it["embedding"] for it in items], dtype=np.float32)
    norms = np.linalg.norm(matrix, axis=1, keepdims=True)
    norms[norms == 0] = 1.0
    matrix = matrix / norms
    passages = [Passage(source=it["source"], chunk_id=it["chunk_id"], text=it["text"]) for it in items]
    logger.info("Loaded RAG index: %d passages from %s", len(passages), p)
    return matrix, passages


def index_path() -> str:
    return os.environ.get("VECTORS_PATH", str(DEFAULT_VECTORS_PATH))


def retrieve(query: str, top_k: int = 3, settings: Settings | None = None) -> list[Passage]:
    """Return the top-k passages by cosine similarity to ``query``."""

    if not query.strip():
        return []
    matrix, passages = _load_index(index_path())
    qvec = np.asarray(embed_query(query, settings), dtype=np.float32)
    qnorm = np.linalg.norm(qvec)
    if qnorm == 0:
        return []
    qvec = qvec / qnorm
    scores = matrix @ qvec
    top_idx = np.argsort(-scores)[:top_k]
    return [
        Passage(
            source=passages[i].source,
            chunk_id=passages[i].chunk_id,
            text=passages[i].text,
            score=float(scores[i]),
        )
        for i in top_idx
    ]


def render_for_prompt(passages: list[Passage]) -> str:
    """Format retrieved passages for stuffing into the system prompt."""

    if not passages:
        return "(nenhum trecho recuperado)"
    blocks = []
    for p in passages:
        blocks.append(f"# Fonte: {p.source}\n{p.text}")
    return "\n\n---\n\n".join(blocks)
