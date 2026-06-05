"""Tests for LLM response parsing (pure-Python; no network)."""

from __future__ import annotations

import json

import pytest

from trauma_assessment.worker import llm


def test_parse_reply_happy_path():
    raw = json.dumps(
        {
            "reply_text": "Estou aqui.",
            "crisis_level": "elevated",
            "needs_handoff": True,
            "redacted_summary": "Resumo sem PII.",
        }
    )
    out = llm._parse_reply(raw)
    assert out.reply_text == "Estou aqui."
    assert out.crisis_level == "elevated"
    assert out.needs_handoff is True


def test_parse_reply_rejects_invalid_crisis_level():
    raw = json.dumps(
        {
            "reply_text": "x",
            "crisis_level": "panic",
            "needs_handoff": False,
            "redacted_summary": "x",
        }
    )
    with pytest.raises(llm.LLMError):
        llm._parse_reply(raw)


def test_parse_reply_rejects_missing_field():
    raw = json.dumps(
        {
            "reply_text": "x",
            "crisis_level": "none",
            "needs_handoff": False,
            # no redacted_summary
        }
    )
    with pytest.raises(llm.LLMError):
        llm._parse_reply(raw)


def test_parse_reply_rejects_non_json():
    with pytest.raises(llm.LLMError):
        llm._parse_reply("not json")


def test_low_confidence_reply_is_safe():
    out = llm.low_confidence_reply()
    assert out.crisis_level == "none"
    assert out.needs_handoff is False
    assert "não consegui entender" in out.reply_text.lower()
