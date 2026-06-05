"""FastAPI application for the WhatsApp webhook receiver.

This service runs on Cloud Run. Its only job is to:

1. Answer Meta's GET verify-subscribe challenge.
2. Verify the HMAC signature on inbound POSTs.
3. Publish the raw payload to Pub/Sub.
4. Return HTTP 200 within the ~10 s window Meta enforces.

Heavy work (media download, STT, LLM, TTS, reply) happens asynchronously in
the worker service.
"""

from __future__ import annotations

import logging

from fastapi import FastAPI, HTTPException, Query, Request, Response

from trauma_assessment.config import get_settings
from trauma_assessment.webhook import publisher, verify

logger = logging.getLogger(__name__)

app = FastAPI(title="trauma_assessment webhook", version="0.1.0")


@app.get("/healthz")
def healthz() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/webhook")
def verify_subscribe(
    hub_mode: str | None = Query(default=None, alias="hub.mode"),
    hub_verify_token: str | None = Query(default=None, alias="hub.verify_token"),
    hub_challenge: str | None = Query(default=None, alias="hub.challenge"),
) -> Response:
    """Meta's subscribe handshake. Echoes the challenge on a valid token."""

    settings = get_settings()
    challenge = verify.verify_subscribe_challenge(
        expected_token=settings.wa_verify_token,
        mode=hub_mode,
        token=hub_verify_token,
        challenge=hub_challenge,
    )
    if challenge is None:
        logger.warning("Webhook verify rejected (mode=%s)", hub_mode)
        raise HTTPException(status_code=403, detail="verify failed")
    return Response(content=challenge, media_type="text/plain")


@app.post("/webhook")
async def receive(request: Request) -> Response:
    """Receive a webhook payload from Meta.

    We read the raw body, verify the signature, publish to Pub/Sub, and return
    200 OK regardless of downstream success - Meta will retry up to 7 days on
    a missed ACK and Pub/Sub already gives us at-least-once delivery for
    processing.
    """

    settings = get_settings()
    body = await request.body()
    signature = request.headers.get("X-Hub-Signature-256")

    if not verify.verify_signature(settings.wa_app_secret, body, signature):
        logger.warning("Rejected webhook: bad or missing signature")
        raise HTTPException(status_code=401, detail="invalid signature")

    try:
        payload = await request.json()
    except Exception:  # noqa: BLE001
        logger.warning("Rejected webhook: invalid JSON")
        raise HTTPException(status_code=400, detail="invalid json") from None

    # Only forward "messages" events to the worker; "statuses" deliveries are
    # discarded to keep the queue clean. Errors here must NEVER prevent the
    # 200 ACK to Meta.
    try:
        if _has_user_messages(payload):
            publisher.publish_inbound(payload)
        else:
            logger.debug("Webhook payload had no user messages, skipping publish")
    except Exception:  # noqa: BLE001
        # We deliberately swallow publish errors so Meta does not retry for
        # 7 days. They are logged for monitoring/alerting.
        logger.exception("Failed to publish webhook payload to Pub/Sub")

    return Response(status_code=200)


def _has_user_messages(payload: dict) -> bool:
    """Return True if the payload contains at least one user message."""

    try:
        for entry in payload.get("entry", []):
            for change in entry.get("changes", []):
                value = change.get("value", {})
                if value.get("messages"):
                    return True
    except (AttributeError, TypeError):
        return False
    return False
