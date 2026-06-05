"""Embed the seed RAG corpus and persist a flat-file index.

Run once after editing anything under ``rag_corpus/``. The result is
``vectors.json`` at the repo root, loaded by :mod:`trauma_assessment.worker.rag`.

    python scripts/build_rag_index.py
"""

from __future__ import annotations

import logging
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src"))

from trauma_assessment.worker import rag  # noqa: E402


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    count = rag.build_index()
    print(f"Wrote {count} chunks to {rag.DEFAULT_VECTORS_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
