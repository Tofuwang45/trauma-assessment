"""Tests for the FastAPI webhook entrypoint."""

from __future__ import annotations

import hmac
import json
from hashlib import sha256

import pytest
from fastapi.testclient import TestClient


def _make_sig(secret: str, body: bytes) -> str:
    return "sha256=" + hmac.new(secret.encode(), body, sha256).hexdigest()


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch) -> TestClient:
    from trauma_assessment.webhook import main as webhook_main

    # No-op publisher so we don't need GCP creds during tests.
    monkeypatch.setattr(webhook_main.publisher, "publish_inbound", lambda payload: "fake-id")
    return TestClient(webhook_main.app)


def test_verify_subscribe_echoes_challenge(client: TestClient) -> None:
    r = client.get(
        "/webhook",
        params={
            "hub.mode": "subscribe",
            "hub.verify_token": "test-verify-token",
            "hub.challenge": "ping",
        },
    )
    assert r.status_code == 200
    assert r.text == "ping"


def test_verify_subscribe_rejects_bad_token(client: TestClient) -> None:
    r = client.get(
        "/webhook",
        params={
            "hub.mode": "subscribe",
            "hub.verify_token": "wrong",
            "hub.challenge": "ping",
        },
    )
    assert r.status_code == 403


def test_post_with_valid_signature_returns_200(client: TestClient, sample_webhook_payload) -> None:
    body = json.dumps(sample_webhook_payload).encode()
    r = client.post(
        "/webhook",
        content=body,
        headers={
            "Content-Type": "application/json",
            "X-Hub-Signature-256": _make_sig("test-app-secret", body),
        },
    )
    assert r.status_code == 200


def test_post_with_bad_signature_is_unauthorized(client: TestClient, sample_webhook_payload) -> None:
    body = json.dumps(sample_webhook_payload).encode()
    r = client.post(
        "/webhook",
        content=body,
        headers={
            "Content-Type": "application/json",
            "X-Hub-Signature-256": "sha256=" + "0" * 64,
        },
    )
    assert r.status_code == 401


def test_post_swallows_publish_failure(monkeypatch: pytest.MonkeyPatch, sample_webhook_payload) -> None:
    """A failing publisher must NOT cause Meta to retry: we still return 200."""

    from trauma_assessment.webhook import main as webhook_main

    def boom(payload):  # noqa: ANN001
        raise RuntimeError("pubsub down")

    monkeypatch.setattr(webhook_main.publisher, "publish_inbound", boom)
    client = TestClient(webhook_main.app)
    body = json.dumps(sample_webhook_payload).encode()
    r = client.post(
        "/webhook",
        content=body,
        headers={
            "Content-Type": "application/json",
            "X-Hub-Signature-256": _make_sig("test-app-secret", body),
        },
    )
    assert r.status_code == 200


def test_post_skips_non_message_events(monkeypatch: pytest.MonkeyPatch) -> None:
    """Status delivery callbacks must not be forwarded to the worker queue."""

    from trauma_assessment.webhook import main as webhook_main

    calls: list[dict] = []
    monkeypatch.setattr(
        webhook_main.publisher, "publish_inbound", lambda payload: calls.append(payload) or "id"
    )
    client = TestClient(webhook_main.app)
    status_payload = {
        "entry": [
            {
                "changes": [
                    {
                        "value": {
                            "statuses": [{"id": "wamid.x", "status": "delivered"}]
                        }
                    }
                ]
            }
        ]
    }
    body = json.dumps(status_payload).encode()
    r = client.post(
        "/webhook",
        content=body,
        headers={
            "Content-Type": "application/json",
            "X-Hub-Signature-256": _make_sig("test-app-secret", body),
        },
    )
    assert r.status_code == 200
    assert calls == []
