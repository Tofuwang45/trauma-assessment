"""PII redaction before persistence.

This module exposes :func:`redact` which the pipeline calls *before* writing
any transcript or summary to Firestore. We prefer Google Cloud DLP for the
heavy lifting (locale-aware named entities + Brazilian-specific infoTypes
like CPF), and fall back to a conservative regex/heuristic pass if Cloud DLP
is unavailable (e.g. during local development without DLP enabled).

The redaction is deliberately one-way - the raw transcript is never persisted.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from typing import Final

from trauma_assessment.config import Settings, get_settings

logger = logging.getLogger(__name__)

# pt-BR / Brazil-specific infoTypes used by Cloud DLP.
DLP_INFO_TYPES: Final[tuple[str, ...]] = (
    "PERSON_NAME",
    "PHONE_NUMBER",
    "STREET_ADDRESS",
    "EMAIL_ADDRESS",
    "BRAZIL_CPF_NUMBER",
    "CREDIT_CARD_NUMBER",
    "IBAN_CODE",
    "LOCATION",
)

# Conservative regex fallbacks for when Cloud DLP is unreachable.
# We err on the side of over-redaction here; this fallback is only used in
# local-dev / tests.
_FALLBACK_PATTERNS: Final[tuple[tuple[str, re.Pattern[str]], ...]] = (
    ("[EMAIL]", re.compile(r"[\w\.-]+@[\w\.-]+\.\w+", re.IGNORECASE)),
    # Brazilian CPF e.g. 123.456.789-00 or 12345678900
    ("[CPF]", re.compile(r"\b\d{3}\.?\d{3}\.?\d{3}-?\d{2}\b")),
    # +55 (11) 91234-5678 / 11912345678 / (11) 1234-5678
    (
        "[PHONE]",
        re.compile(r"(?:\+?55\s*)?\(?\d{2}\)?\s*9?\d{4}[-\s]?\d{4}"),
    ),
    # Generic Brazilian CEP 12345-678
    ("[CEP]", re.compile(r"\b\d{5}-?\d{3}\b")),
)


@dataclass(frozen=True)
class RedactionResult:
    text: str
    backend: str  # "dlp" or "fallback"


class PIIError(RuntimeError):
    pass


_dlp_client = None


def _get_dlp_client():
    global _dlp_client
    if _dlp_client is None:
        from google.cloud import dlp_v2

        _dlp_client = dlp_v2.DlpServiceClient()
    return _dlp_client


def _redact_with_dlp(text: str, settings: Settings) -> str:
    """Call Cloud DLP ``deidentifyContent`` with infoType-name replacement."""

    from google.cloud import dlp_v2

    client = _get_dlp_client()
    parent = f"projects/{settings.gcp_project}/locations/{settings.gcp_region}"
    info_types = [{"name": name} for name in DLP_INFO_TYPES]
    inspect_config = {"info_types": info_types, "include_quote": False}
    deidentify_config = {
        "info_type_transformations": {
            "transformations": [
                {
                    "primitive_transformation": {
                        "replace_with_info_type_config": dlp_v2.ReplaceWithInfoTypeConfig()
                    }
                }
            ]
        }
    }
    item = {"value": text}
    response = client.deidentify_content(
        request={
            "parent": parent,
            "deidentify_config": deidentify_config,
            "inspect_config": inspect_config,
            "item": item,
        }
    )
    return response.item.value


def _redact_with_fallback(text: str) -> str:
    """Best-effort, pattern-based PII removal for local development."""

    redacted = text
    for replacement, pattern in _FALLBACK_PATTERNS:
        redacted = pattern.sub(replacement, redacted)
    return redacted


def redact(text: str, settings: Settings | None = None) -> RedactionResult:
    """Redact PII from ``text`` and return the cleaned string plus backend used.

    If Cloud DLP fails we never raise - we degrade to the regex fallback and
    log a warning. PII redaction must never block delivery of a crisis reply
    to the user.
    """

    if not text:
        return RedactionResult(text="", backend="noop")

    settings = settings or get_settings()
    if settings.gcp_project:
        try:
            cleaned = _redact_with_dlp(text, settings)
            return RedactionResult(text=cleaned, backend="dlp")
        except Exception as exc:  # noqa: BLE001
            logger.warning("Cloud DLP redaction failed, using fallback: %s", exc)
    return RedactionResult(text=_redact_with_fallback(text), backend="fallback")
