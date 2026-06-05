"""Tests for the PII redaction fallback (Cloud DLP path is integration-only)."""

from __future__ import annotations

from trauma_assessment.worker import pii


def test_fallback_redacts_email():
    cleaned = pii._redact_with_fallback("Contate-me em joao@example.com hoje")
    assert "[EMAIL]" in cleaned
    assert "example.com" not in cleaned


def test_fallback_redacts_cpf_formatted():
    cleaned = pii._redact_with_fallback("Meu CPF é 123.456.789-09 ok?")
    assert "[CPF]" in cleaned
    assert "123.456.789-09" not in cleaned


def test_fallback_redacts_cpf_unformatted():
    cleaned = pii._redact_with_fallback("CPF 12345678909")
    assert "[CPF]" in cleaned


def test_fallback_redacts_brazilian_phone_full():
    cleaned = pii._redact_with_fallback("liga para +55 11 91234-5678 por favor")
    assert "[PHONE]" in cleaned
    assert "91234-5678" not in cleaned


def test_fallback_redacts_cep():
    cleaned = pii._redact_with_fallback("CEP 01310-100")
    assert "[CEP]" in cleaned


def test_redact_returns_noop_for_empty_string():
    result = pii.redact("")
    assert result.text == ""
    assert result.backend == "noop"


def test_redact_uses_fallback_when_no_project_configured():
    # conftest sets GCP_PROJECT="" so DLP path is skipped
    result = pii.redact("CPF 123.456.789-09, fone 11 91234-5678")
    assert result.backend == "fallback"
    assert "[CPF]" in result.text
    assert "[PHONE]" in result.text
