"""Test fixtures shared across the suite.

We deliberately set minimal env so the pydantic-settings loader can succeed
without a real ``.env`` file and without any Google credentials. Tests that
hit specific code paths (DLP, Pub/Sub, etc.) monkeypatch the relevant client
factories.
"""

from __future__ import annotations

import os

import pytest


@pytest.fixture(autouse=True)
def _isolate_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    # Ensure secret-resolution from Secret Manager is skipped during tests.
    monkeypatch.setenv("USE_ENV_SECRETS_ONLY", "true")
    monkeypatch.setenv("WA_VERIFY_TOKEN", "test-verify-token")
    monkeypatch.setenv("WA_APP_SECRET", "test-app-secret")
    monkeypatch.setenv("WA_ACCESS_TOKEN", "test-access-token")
    monkeypatch.setenv("WA_PHONE_NUMBER_ID", "1234567890")
    monkeypatch.setenv("GCP_PROJECT", "")  # empty so DLP/firestore are skipped/mocked
    monkeypatch.setenv("GCS_SCRATCH_BUCKET", "")
    # Clear cached settings instance between tests.
    from trauma_assessment.config import reset_settings_cache

    reset_settings_cache()
    yield
    reset_settings_cache()


@pytest.fixture
def sample_webhook_payload() -> dict:
    """A minimal but realistic inbound audio webhook payload."""

    return {
        "object": "whatsapp_business_account",
        "entry": [
            {
                "id": "WABA_ID",
                "changes": [
                    {
                        "field": "messages",
                        "value": {
                            "messaging_product": "whatsapp",
                            "metadata": {
                                "display_phone_number": "+5511999999999",
                                "phone_number_id": "1234567890",
                            },
                            "contacts": [
                                {"profile": {"name": "Teste"}, "wa_id": "5511988887777"}
                            ],
                            "messages": [
                                {
                                    "from": "5511988887777",
                                    "id": "wamid.TESTMESSAGEID",
                                    "timestamp": "1700000000",
                                    "type": "audio",
                                    "audio": {
                                        "id": "MEDIA_ID_123",
                                        "mime_type": "audio/ogg; codecs=opus",
                                        "sha256": "deadbeef",
                                        "voice": True,
                                    },
                                }
                            ],
                        },
                    }
                ],
            }
        ],
    }


@pytest.fixture
def project_root() -> str:
    return os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
