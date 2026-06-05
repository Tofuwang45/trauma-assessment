"""Vertex AI Gemini orchestrator.

We use the unified ``google-genai`` SDK pointing at Vertex AI with a strict
JSON-schema response so the worker can reliably parse the bot's reply,
crisis level and the redacted summary that gets persisted.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from typing import Literal

from trauma_assessment.config import Settings, get_settings
from trauma_assessment.worker import prompts, rag

logger = logging.getLogger(__name__)


CrisisLevel = Literal["none", "elevated", "acute"]


@dataclass(frozen=True)
class BotReply:
    reply_text: str
    crisis_level: CrisisLevel
    needs_handoff: bool
    redacted_summary: str

    def to_dict(self) -> dict:
        return {
            "reply_text": self.reply_text,
            "crisis_level": self.crisis_level,
            "needs_handoff": self.needs_handoff,
            "redacted_summary": self.redacted_summary,
        }


class LLMError(RuntimeError):
    pass


_client = None


def _get_client(settings: Settings):
    global _client
    if _client is None:
        from google import genai

        _client = genai.Client(
            vertexai=True,
            project=settings.gcp_project,
            location=settings.vertex_location,
        )
    return _client


_RESPONSE_SCHEMA = {
    "type": "object",
    "properties": {
        "reply_text": {"type": "string"},
        "crisis_level": {"type": "string", "enum": ["none", "elevated", "acute"]},
        "needs_handoff": {"type": "boolean"},
        "redacted_summary": {"type": "string"},
    },
    "required": ["reply_text", "crisis_level", "needs_handoff", "redacted_summary"],
}


def generate_reply(
    transcript: str,
    confidence: float,
    passages: list[rag.Passage] | None = None,
    settings: Settings | None = None,
) -> BotReply:
    """Ask Gemini for a trauma-informed, RAG-grounded structured reply."""

    settings = settings or get_settings()
    from google.genai import types

    rag_block = rag.render_for_prompt(passages or [])
    user_turn = prompts.render_user_turn(transcript, rag_block, confidence)

    client = _get_client(settings)
    config = types.GenerateContentConfig(
        system_instruction=prompts.SYSTEM_PROMPT_PT_BR,
        temperature=0.3,
        top_p=0.95,
        max_output_tokens=600,
        response_mime_type="application/json",
        response_schema=_RESPONSE_SCHEMA,
        safety_settings=[
            types.SafetySetting(
                category=types.HarmCategory.HARM_CATEGORY_DANGEROUS_CONTENT,
                threshold=types.HarmBlockThreshold.BLOCK_ONLY_HIGH,
            ),
            types.SafetySetting(
                category=types.HarmCategory.HARM_CATEGORY_HATE_SPEECH,
                threshold=types.HarmBlockThreshold.BLOCK_ONLY_HIGH,
            ),
            types.SafetySetting(
                category=types.HarmCategory.HARM_CATEGORY_SEXUALLY_EXPLICIT,
                threshold=types.HarmBlockThreshold.BLOCK_ONLY_HIGH,
            ),
            types.SafetySetting(
                category=types.HarmCategory.HARM_CATEGORY_HARASSMENT,
                threshold=types.HarmBlockThreshold.BLOCK_ONLY_HIGH,
            ),
        ],
    )

    try:
        response = client.models.generate_content(
            model=settings.gemini_model,
            contents=user_turn,
            config=config,
        )
    except Exception as exc:  # noqa: BLE001
        raise LLMError(f"Gemini generate_content failed: {exc}") from exc

    return _parse_reply(response.text)


def _parse_reply(raw: str | None) -> BotReply:
    if not raw:
        raise LLMError("Gemini returned empty response")
    try:
        obj = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise LLMError(f"Gemini returned non-JSON: {raw[:200]!r}") from exc

    try:
        reply = BotReply(
            reply_text=str(obj["reply_text"]).strip(),
            crisis_level=obj["crisis_level"],
            needs_handoff=bool(obj["needs_handoff"]),
            redacted_summary=str(obj["redacted_summary"]).strip(),
        )
    except KeyError as exc:
        raise LLMError(f"Gemini response missing field: {exc}") from exc

    if reply.crisis_level not in ("none", "elevated", "acute"):
        raise LLMError(f"invalid crisis_level: {reply.crisis_level}")
    if not reply.reply_text:
        raise LLMError("Gemini returned empty reply_text")
    return reply


def low_confidence_reply() -> BotReply:
    """Hard-coded safe response used when STT confidence is too low.

    We never call Gemini in this case to avoid hallucinated answers to a
    distressed user we did not understand.
    """

    return BotReply(
        reply_text=(
            "Eu não consegui entender bem o áudio. "
            "Você pode repetir ou, se preferir, me mandar por texto. "
            "Estou aqui."
        ),
        crisis_level="none",
        needs_handoff=False,
        redacted_summary="Áudio não compreendido; pedido de repetição.",
    )
