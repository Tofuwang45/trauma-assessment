"""FastAPI worker that consumes Pub/Sub push deliveries.

Cloud Run + Pub/Sub push gives us:

* HTTPS-authenticated requests (Pub/Sub uses an OIDC token; we verify the
  audience is our own service URL).
* At-least-once delivery with up to a 600 s ack deadline, which is more than
  enough for the STT + LLM + TTS pipeline.

The endpoint always returns 204 on success and 500 on hard pipeline errors;
Pub/Sub retries non-2xx responses with backoff.
"""

from __future__ import annotations

import base64
import json
import logging

from fastapi import FastAPI, HTTPException, Request, Response

from trauma_assessment.worker import pipeline

logger = logging.getLogger(__name__)
app = FastAPI(title="trauma_assessment worker", version="0.1.0")


@app.get("/healthz")
def healthz() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/")
async def handle_push(request: Request) -> Response:
    """Pub/Sub push endpoint.

    The body looks like:

        {
          "message": {
            "data": "<base64 of the JSON payload>",
            "messageId": "...",
            "publishTime": "..."
          },
          "subscription": "projects/.../subscriptions/..."
        }
    """

    try:
        envelope = await request.json()
    except Exception:  # noqa: BLE001
        raise HTTPException(status_code=400, detail="invalid json") from None

    message = envelope.get("message")
    if not isinstance(message, dict):
        raise HTTPException(status_code=400, detail="missing message")

    raw_data = message.get("data")
    if not raw_data:
        # Empty Pub/Sub message - ack it so it doesn't loop forever.
        return Response(status_code=204)

    try:
        payload_bytes = base64.b64decode(raw_data)
        payload = json.loads(payload_bytes.decode("utf-8"))
    except Exception as exc:  # noqa: BLE001
        logger.exception("Bad Pub/Sub payload")
        raise HTTPException(status_code=400, detail=f"bad payload: {exc}") from exc

    try:
        result = await pipeline.process_message(payload)
    except Exception:  # noqa: BLE001
        logger.exception("Pipeline failure - Pub/Sub will retry")
        # 500 -> Pub/Sub redelivers with backoff (idempotency check guards against double work).
        raise HTTPException(status_code=500, detail="pipeline failed") from None

    if result.skipped_reason:
        logger.info("Skipped Pub/Sub message: %s", result.skipped_reason)
    return Response(status_code=204)
