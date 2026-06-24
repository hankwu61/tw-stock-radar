"""Tests for config settings properties."""
from __future__ import annotations

from config.settings import settings


def test_settings_capability_gates():
    # Verify capability gates are boolean properties and do not raise TypeErrors.
    assert isinstance(settings.finnhub_enabled, bool)
    assert isinstance(settings.fmp_enabled, bool)
    assert isinstance(settings.llm_enabled, bool)
    assert isinstance(settings.telegram_enabled, bool)
    assert isinstance(settings.email_enabled, bool)
