"""HMAC verification helpers for inbound WhatsApp webhooks.

Meta signs every webhook payload with the app secret using HMAC-SHA256 and
puts the result in the ``X-Hub-Signature-256`` header as ``sha256=<hex>``.
We verify it with :func:`hmac.compare_digest` to avoid timing attacks.
"""

from __future__ import annotations

import hmac
from hashlib import sha256


def compute_signature(app_secret: str, body: bytes) -> str:
    """Return the ``sha256=<hex>`` value that Meta would produce."""

    mac = hmac.new(app_secret.encode("utf-8"), body, sha256)
    return f"sha256={mac.hexdigest()}"


def verify_signature(app_secret: str, body: bytes, header_value: str | None) -> bool:
    """Constant-time verify the ``X-Hub-Signature-256`` header.

    Returns False if the header is missing, malformed, or does not match.
    """

    if not header_value or not header_value.startswith("sha256="):
        return False
    expected = compute_signature(app_secret, body)
    return hmac.compare_digest(expected, header_value)


def verify_subscribe_challenge(
    expected_token: str,
    mode: str | None,
    token: str | None,
    challenge: str | None,
) -> str | None:
    """Validate Meta's webhook verify-subscribe handshake.

    Returns the challenge string to echo back on success, or None on failure.
    """

    if (
        mode == "subscribe"
        and token
        and expected_token
        and challenge
        and hmac.compare_digest(token, expected_token)
    ):
        return challenge
    return None
