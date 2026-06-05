"""Configuration for the trauma_assessment services.

Settings are read from environment variables (or a local ``.env`` file when
present). Sensitive values (WhatsApp tokens, the app secret) are fetched from
Google Secret Manager when ``USE_ENV_SECRETS_ONLY`` is false and a project is
configured. This lets the same code run on a developer laptop (env-only) and
on Cloud Run (Secret Manager, no plaintext secrets in env).
"""

from __future__ import annotations

import functools
import logging
import os
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

logger = logging.getLogger(__name__)

# Sentinel value used in .env.example. If a "secret" still has this value, we
# treat it as unset and try Secret Manager.
_PLACEHOLDER_PREFIX = "replace-with-"


class Settings(BaseSettings):
    """Process-wide configuration.

    Build via :func:`get_settings` (cached) rather than constructing directly.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # GCP
    gcp_project: str = Field(default="", validation_alias="GCP_PROJECT")
    gcp_region: str = Field(default="southamerica-east1", validation_alias="GCP_REGION")

    # Pub/Sub
    pubsub_inbound_topic: str = Field(default="wa-inbound", validation_alias="PUBSUB_INBOUND_TOPIC")
    pubsub_handoff_topic: str = Field(
        default="human-handoff", validation_alias="PUBSUB_HANDOFF_TOPIC"
    )

    # GCS
    gcs_scratch_bucket: str = Field(default="", validation_alias="GCS_SCRATCH_BUCKET")

    # Firestore
    firestore_database: str = Field(default="(default)", validation_alias="FIRESTORE_DATABASE")

    # WhatsApp (treated as secrets where appropriate)
    wa_verify_token: str = Field(default="", validation_alias="WA_VERIFY_TOKEN")
    wa_app_secret: str = Field(default="", validation_alias="WA_APP_SECRET")
    wa_access_token: str = Field(default="", validation_alias="WA_ACCESS_TOKEN")
    wa_phone_number_id: str = Field(default="", validation_alias="WA_PHONE_NUMBER_ID")
    wa_graph_version: str = Field(default="v21.0", validation_alias="WA_GRAPH_VERSION")

    # Vertex AI / Gemini
    vertex_location: str = Field(default="us-central1", validation_alias="VERTEX_LOCATION")
    gemini_model: str = Field(default="gemini-2.5-flash", validation_alias="GEMINI_MODEL")
    embedding_model: str = Field(
        default="text-embedding-005", validation_alias="EMBEDDING_MODEL"
    )

    # TTS
    tts_voice_name: str = Field(
        default="pt-BR-Chirp3-HD-Achernar", validation_alias="TTS_VOICE_NAME"
    )
    tts_language_code: str = Field(default="pt-BR", validation_alias="TTS_LANGUAGE_CODE")

    # STT
    stt_recognizer_location: str = Field(
        default="southamerica-east1", validation_alias="STT_RECOGNIZER_LOCATION"
    )
    stt_model: str = Field(default="chirp_2", validation_alias="STT_MODEL")
    stt_language_code: str = Field(default="pt-BR", validation_alias="STT_LANGUAGE_CODE")
    stt_confidence_threshold: float = Field(
        default=0.6, validation_alias="STT_CONFIDENCE_THRESHOLD"
    )

    # Behavior
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = Field(
        default="INFO", validation_alias="LOG_LEVEL"
    )
    conversation_ttl_days: int = Field(default=30, validation_alias="CONVERSATION_TTL_DAYS")

    # Local-dev escape hatch
    use_env_secrets_only: bool = Field(default=True, validation_alias="USE_ENV_SECRETS_ONLY")

    @property
    def wa_graph_base_url(self) -> str:
        return f"https://graph.facebook.com/{self.wa_graph_version}"

    @property
    def pubsub_inbound_topic_path(self) -> str:
        return f"projects/{self.gcp_project}/topics/{self.pubsub_inbound_topic}"

    @property
    def pubsub_handoff_topic_path(self) -> str:
        return f"projects/{self.gcp_project}/topics/{self.pubsub_handoff_topic}"

    @property
    def stt_recognizer_parent(self) -> str:
        # Speech v2 recognizers are scoped per project/location.
        return f"projects/{self.gcp_project}/locations/{self.stt_recognizer_location}"


# Names of secrets we will attempt to resolve from Secret Manager.
_SECRET_FIELDS: tuple[str, ...] = (
    "wa_verify_token",
    "wa_app_secret",
    "wa_access_token",
)


def _looks_unset(value: str) -> bool:
    return not value or value.startswith(_PLACEHOLDER_PREFIX)


def _resolve_secrets(settings: Settings) -> Settings:
    """Fill in missing secret fields from Secret Manager when configured."""

    if settings.use_env_secrets_only or not settings.gcp_project:
        return settings

    missing = [name for name in _SECRET_FIELDS if _looks_unset(getattr(settings, name))]
    if not missing:
        return settings

    try:
        from google.cloud import secretmanager  # local import keeps cold-start cheap
    except ImportError:  # pragma: no cover - dependency guard
        logger.warning("google-cloud-secret-manager not installed; skipping secret fetch")
        return settings

    client = secretmanager.SecretManagerServiceClient()
    for name in missing:
        secret_id = name.upper()  # WA_VERIFY_TOKEN, WA_APP_SECRET, WA_ACCESS_TOKEN
        resource = f"projects/{settings.gcp_project}/secrets/{secret_id}/versions/latest"
        try:
            response = client.access_secret_version(name=resource)
            value = response.payload.data.decode("utf-8")
            object.__setattr__(settings, name, value)
            logger.info("Loaded secret %s from Secret Manager", secret_id)
        except Exception as exc:  # noqa: BLE001 - log and keep going
            logger.warning("Could not load %s from Secret Manager: %s", secret_id, exc)

    return settings


@functools.lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return a process-wide :class:`Settings` instance."""

    settings = Settings()
    settings = _resolve_secrets(settings)
    logging.basicConfig(level=settings.log_level)
    return settings


def reset_settings_cache() -> None:
    """Test helper to clear the cached settings."""

    get_settings.cache_clear()
    # Also clear any cached env that might leak between tests.
    for key in list(os.environ.keys()):  # pragma: no cover - test convenience
        if key.startswith("WA_") and os.environ[key].startswith(_PLACEHOLDER_PREFIX):
            del os.environ[key]
