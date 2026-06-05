"""Firestore-backed conversation store.

Collections
-----------

``processed_messages/{wa_message_id}``
    Idempotency markers. WhatsApp may redeliver a message and Pub/Sub
    guarantees at-least-once delivery; this collection lets us detect and
    skip duplicates with a single conditional ``create``.

``conversations/{conversation_id}/turns/{turn_id}``
    Append-only turn log. Each turn stores **only** the redacted summary
    plus metadata. Raw transcripts and audio are never persisted here.

Each top-level conversation doc carries an ``expires_at`` timestamp so a
Firestore TTL policy on that field can automatically purge old records
(LGPD data-minimization).
"""

from __future__ import annotations

import hashlib
import logging
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from trauma_assessment.config import Settings, get_settings

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class TurnRecord:
    conversation_id: str
    turn_id: str
    user_wa_id_hash: str
    crisis_level: str
    needs_handoff: bool
    redacted_summary: str
    stt_confidence: float
    stt_backend: str
    pii_backend: str
    created_at: datetime


_client = None


def _get_client(settings: Settings):
    global _client
    if _client is None:
        from google.cloud import firestore

        # Note: pass project even though ADC has one - we want the same DB
        # used in dev and prod.
        _client = firestore.Client(project=settings.gcp_project, database=settings.firestore_database)
    return _client


def hash_wa_id(wa_id: str) -> str:
    """One-way hash for the user's WhatsApp number. Stored instead of raw.

    Uses SHA-256 with no salt; this is enough to correlate turns from the
    same user *within this database* without exposing the raw phone number
    to humans browsing the data.
    """

    return hashlib.sha256(wa_id.encode("utf-8")).hexdigest()


def conversation_id_for(wa_id: str) -> str:
    """Stable conversation id derived from the user's number.

    For the MVP we treat one user == one rolling conversation. A v2 with
    long-term memory would shard this by time-window or session.
    """

    return f"conv_{hash_wa_id(wa_id)[:16]}"


def mark_processed_if_new(wa_message_id: str, settings: Settings | None = None) -> bool:
    """Atomic idempotency check.

    Returns True if this is the first time we see ``wa_message_id`` and we
    successfully claimed it; False if a duplicate.
    """

    settings = settings or get_settings()
    client = _get_client(settings)
    doc_ref = client.collection("processed_messages").document(wa_message_id)
    try:
        doc_ref.create(
            {
                "processed_at": datetime.now(UTC),
                "expires_at": datetime.now(UTC) + timedelta(days=7),
            }
        )
        return True
    except Exception as exc:  # noqa: BLE001 - google.cloud.exceptions.AlreadyExists is the expected case
        # AlreadyExists -> duplicate. Any other error -> log and treat as duplicate
        # to be conservative (Meta retries are safer than double-replying).
        logger.info("mark_processed_if_new(%s): %s", wa_message_id, exc)
        return False


def append_turn(turn: TurnRecord, settings: Settings | None = None) -> None:
    """Persist a turn under ``conversations/{id}/turns/{turn_id}``.

    Only the redacted summary is stored. The raw transcript and the audio
    bytes are intentionally never written to disk.
    """

    settings = settings or get_settings()
    client = _get_client(settings)
    conv_ref = client.collection("conversations").document(turn.conversation_id)
    expires_at = datetime.now(UTC) + timedelta(days=settings.conversation_ttl_days)

    # Upsert conversation doc with refreshed TTL.
    conv_ref.set(
        {
            "user_wa_id_hash": turn.user_wa_id_hash,
            "last_seen_at": turn.created_at,
            "expires_at": expires_at,
        },
        merge=True,
    )

    conv_ref.collection("turns").document(turn.turn_id).set(
        {
            "turn_id": turn.turn_id,
            "crisis_level": turn.crisis_level,
            "needs_handoff": turn.needs_handoff,
            "redacted_summary": turn.redacted_summary,
            "stt_confidence": turn.stt_confidence,
            "stt_backend": turn.stt_backend,
            "pii_backend": turn.pii_backend,
            "created_at": turn.created_at,
            "expires_at": expires_at,
        }
    )


def new_turn_id() -> str:
    return uuid.uuid4().hex
