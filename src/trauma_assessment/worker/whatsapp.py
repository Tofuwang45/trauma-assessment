"""Async WhatsApp Cloud API client used by the worker.

Covers the three calls we need:

* :func:`get_media_url` - resolve a media id to a temporary download URL.
* :func:`download_media` - fetch the raw bytes (OAuth Bearer required).
* :func:`upload_media` - upload outbound audio and get a 30-day media id back.
* :func:`send_voice_note` - dispatch the actual message that references the
  uploaded id.

Each call uses ``httpx.AsyncClient`` so the worker can fan out without
blocking the event loop.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

import httpx

from trauma_assessment.config import Settings, get_settings

logger = logging.getLogger(__name__)

# Meta's media download URL TTL.
MEDIA_URL_TTL_SECONDS = 5 * 60
# Inbound media id lifetime (then they 404 permanently).
INBOUND_MEDIA_LIFETIME_DAYS = 7
# Outbound media id lifetime.
OUTBOUND_MEDIA_LIFETIME_DAYS = 30


class WhatsAppError(RuntimeError):
    """Raised when a WhatsApp Cloud API call fails."""


@dataclass(frozen=True)
class MediaMetadata:
    url: str
    mime_type: str
    sha256: str
    file_size: int
    media_id: str


class WhatsAppClient:
    """Thin async client around the WhatsApp Cloud API."""

    def __init__(self, settings: Settings | None = None, client: httpx.AsyncClient | None = None):
        self._settings = settings or get_settings()
        self._client = client or httpx.AsyncClient(timeout=30.0)
        self._owns_client = client is None

    async def __aenter__(self) -> WhatsAppClient:
        return self

    async def __aexit__(self, exc_type, exc, tb) -> None:
        await self.aclose()

    async def aclose(self) -> None:
        if self._owns_client:
            await self._client.aclose()

    @property
    def _auth_headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self._settings.wa_access_token}"}

    @property
    def _base_url(self) -> str:
        return self._settings.wa_graph_base_url

    async def get_media_url(self, media_id: str) -> MediaMetadata:
        """Resolve a media id to its temporary (5-minute) download URL."""

        url = f"{self._base_url}/{media_id}"
        response = await self._client.get(url, headers=self._auth_headers)
        if response.status_code != 200:
            raise WhatsAppError(
                f"get_media_url({media_id}) failed: HTTP {response.status_code} {response.text}"
            )
        body = response.json()
        try:
            return MediaMetadata(
                url=body["url"],
                mime_type=body.get("mime_type", "application/octet-stream"),
                sha256=body.get("sha256", ""),
                file_size=int(body.get("file_size", 0)),
                media_id=media_id,
            )
        except KeyError as exc:
            raise WhatsAppError(f"unexpected media metadata: {body}") from exc

    async def download_media(self, media_url: str) -> bytes:
        """Download the binary payload of a previously-resolved media URL."""

        response = await self._client.get(media_url, headers=self._auth_headers)
        if response.status_code != 200:
            raise WhatsAppError(
                f"download_media failed: HTTP {response.status_code} {response.text[:200]}"
            )
        return response.content

    async def upload_media(self, data: bytes, mime_type: str = "audio/ogg") -> str:
        """Upload outbound audio and return its 30-day media id."""

        url = f"{self._base_url}/{self._settings.wa_phone_number_id}/media"
        files = {
            "file": ("reply.ogg", data, mime_type),
            "messaging_product": (None, "whatsapp"),
            "type": (None, mime_type),
        }
        response = await self._client.post(url, headers=self._auth_headers, files=files)
        if response.status_code != 200:
            raise WhatsAppError(
                f"upload_media failed: HTTP {response.status_code} {response.text}"
            )
        body = response.json()
        media_id = body.get("id")
        if not media_id:
            raise WhatsAppError(f"upload_media missing id: {body}")
        return media_id

    async def send_voice_note(self, to: str, media_id: str) -> dict:
        """Send a previously-uploaded audio file as a native WhatsApp voice note.

        Setting ``voice=true`` makes the WhatsApp client render the message
        with the waveform/play-head UI instead of as a generic attachment.
        """

        url = f"{self._base_url}/{self._settings.wa_phone_number_id}/messages"
        payload = {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": to,
            "type": "audio",
            "audio": {"id": media_id, "voice": True},
        }
        response = await self._client.post(url, headers=self._auth_headers, json=payload)
        if response.status_code != 200:
            raise WhatsAppError(
                f"send_voice_note failed: HTTP {response.status_code} {response.text}"
            )
        return response.json()

    async def send_text(self, to: str, text: str) -> dict:
        """Send a plain text message (used for fallbacks / opt-out instructions)."""

        url = f"{self._base_url}/{self._settings.wa_phone_number_id}/messages"
        payload = {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": to,
            "type": "text",
            "text": {"preview_url": False, "body": text},
        }
        response = await self._client.post(url, headers=self._auth_headers, json=payload)
        if response.status_code != 200:
            raise WhatsAppError(
                f"send_text failed: HTTP {response.status_code} {response.text}"
            )
        return response.json()


async def fetch_audio(media_id: str, client: WhatsAppClient) -> tuple[bytes, MediaMetadata]:
    """Convenience helper: resolve and download in one shot."""

    metadata = await client.get_media_url(media_id)
    data = await client.download_media(metadata.url)
    return data, metadata
