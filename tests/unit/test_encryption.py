"""Tests for Fernet encryption helpers."""

from __future__ import annotations

import pytest

from vci_hub.security.encryption import decrypt_value, encrypt_value, mask_secret


@pytest.mark.unit
def test_round_trip() -> None:
    token = encrypt_value("super-secret")
    assert token != "super-secret"
    assert decrypt_value(token) == "super-secret"


@pytest.mark.unit
def test_round_trip_unicode() -> None:
    s = "🔐 unicode value ✓"
    assert decrypt_value(encrypt_value(s)) == s


@pytest.mark.unit
def test_mask_secret() -> None:
    assert mask_secret("abc") == "***"
    assert mask_secret("sk_live_abcdef1234") == "**************1234"
    assert mask_secret("") == ""
    assert mask_secret(None) == ""
