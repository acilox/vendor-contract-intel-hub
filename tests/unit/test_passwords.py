"""Tests for password hashing."""

from __future__ import annotations

import pytest

from vci_hub.security.passwords import hash_password, verify_password


@pytest.mark.unit
def test_round_trip() -> None:
    hashed = hash_password("hunter2")
    assert hashed != "hunter2"
    assert verify_password("hunter2", hashed) is True
    assert verify_password("WRONG", hashed) is False


@pytest.mark.unit
def test_long_password() -> None:
    long_password = "a" * 200
    hashed = hash_password(long_password)
    assert verify_password(long_password, hashed) is True
