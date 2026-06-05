"""Tests for HMAC verification of WhatsApp webhook signatures."""

from __future__ import annotations

import hmac
from hashlib import sha256

from trauma_assessment.webhook import verify


def _make_sig(secret: str, body: bytes) -> str:
    return "sha256=" + hmac.new(secret.encode(), body, sha256).hexdigest()


def test_compute_signature_matches_external_hmac():
    body = b'{"hello":"world"}'
    assert verify.compute_signature("s3cr3t", body) == _make_sig("s3cr3t", body)


def test_verify_signature_accepts_correct():
    body = b"payload"
    secret = "shh"
    header = _make_sig(secret, body)
    assert verify.verify_signature(secret, body, header) is True


def test_verify_signature_rejects_wrong_secret():
    body = b"payload"
    header = _make_sig("wrong", body)
    assert verify.verify_signature("right", body, header) is False


def test_verify_signature_rejects_missing_or_malformed():
    body = b"payload"
    assert verify.verify_signature("secret", body, None) is False
    assert verify.verify_signature("secret", body, "") is False
    assert verify.verify_signature("secret", body, "md5=abc") is False


def test_verify_signature_rejects_tampered_body():
    body = b"payload"
    header = _make_sig("secret", body)
    assert verify.verify_signature("secret", b"tampered", header) is False


def test_verify_subscribe_challenge_success():
    out = verify.verify_subscribe_challenge(
        expected_token="abc", mode="subscribe", token="abc", challenge="42"
    )
    assert out == "42"


def test_verify_subscribe_challenge_rejects_bad_mode():
    assert (
        verify.verify_subscribe_challenge(
            expected_token="abc", mode="unsubscribe", token="abc", challenge="42"
        )
        is None
    )


def test_verify_subscribe_challenge_rejects_bad_token():
    assert (
        verify.verify_subscribe_challenge(
            expected_token="abc", mode="subscribe", token="zzz", challenge="42"
        )
        is None
    )


def test_verify_subscribe_challenge_rejects_missing_fields():
    assert (
        verify.verify_subscribe_challenge(
            expected_token="abc", mode=None, token=None, challenge=None
        )
        is None
    )
