"""Thin wrapper around Pub/Sub for the inbound webhook topic.

The publisher client is lazily constructed so the FastAPI app can be imported
in test environments without GCP credentials.
"""

from __future__ import annotations

import json
import logging
from typing import Any

from trauma_assessment.config import get_settings

logger = logging.getLogger(__name__)

_publisher = None  # google.cloud.pubsub_v1.PublisherClient | None


def _client():
    global _publisher
    if _publisher is None:
        from google.cloud import pubsub_v1

        _publisher = pubsub_v1.PublisherClient()
    return _publisher


def publish_inbound(payload: dict[str, Any]) -> str:
    """Publish a webhook payload to the inbound topic and return the message id."""

    settings = get_settings()
    topic_path = settings.pubsub_inbound_topic_path
    data = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    future = _client().publish(topic_path, data=data)
    message_id = future.result(timeout=5.0)
    logger.info("Published webhook to %s (message_id=%s)", topic_path, message_id)
    return message_id
