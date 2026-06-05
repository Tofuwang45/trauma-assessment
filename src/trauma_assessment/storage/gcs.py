"""GCS scratch bucket for short-lived audio artifacts.

The bucket is created with a 1-day Object Lifecycle policy by
``infra/bootstrap.sh``. We never rely on the GCS object for the request
path - the worker already has the audio in memory - but we optionally
write a copy keyed by message id while debugging.

Set ``GCS_SCRATCH_BUCKET`` empty to disable uploads.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta

from trauma_assessment.config import Settings, get_settings

logger = logging.getLogger(__name__)


_client = None


def _get_client():
    global _client
    if _client is None:
        from google.cloud import storage

        _client = storage.Client()
    return _client


def upload_scratch_audio(
    key: str,
    data: bytes,
    content_type: str = "audio/ogg",
    settings: Settings | None = None,
) -> str | None:
    """Upload a transient blob to the scratch bucket.

    Returns the ``gs://`` URI on success, or None if scratch storage is
    disabled or the upload failed (failures are logged, never raised).
    """

    settings = settings or get_settings()
    if not settings.gcs_scratch_bucket:
        return None

    try:
        bucket = _get_client().bucket(settings.gcs_scratch_bucket)
        blob = bucket.blob(key)
        blob.metadata = {
            "uploaded_at": datetime.now(UTC).isoformat(),
            # advisory; the real TTL comes from the bucket lifecycle policy
            "expires_at": (datetime.now(UTC) + timedelta(days=1)).isoformat(),
        }
        blob.upload_from_string(data, content_type=content_type)
        uri = f"gs://{settings.gcs_scratch_bucket}/{key}"
        logger.info("Uploaded scratch audio to %s (%d bytes)", uri, len(data))
        return uri
    except Exception:  # noqa: BLE001
        logger.exception("Failed to upload scratch audio %s", key)
        return None
